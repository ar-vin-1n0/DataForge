"""Personal library, dataset organization and review discussions."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import select

from app.api.dependencies import DB, Current, Page, workspace_access
from app.core.permissions import Permission
from app.models import Dataset, DatasetColumn, DraftRecord, Transformation
from app.models.dataset_tag import DatasetTag
from app.models.favorite import Favorite
from app.models.notification_preference import NotificationPreference
from app.models.recent_resource import RecentResource
from app.models.review_comment import ReviewComment
from app.models.saved_view import SavedView
from app.schemas.dataset import DatasetCreate, DatasetResponse
from app.services import datasets, publication
from app.services.tenant_access import lock_users
from app.services.transformations.engine import read_table

router = APIRouter(tags=["studio"])
workspace = "/workspaces/{workspace_id}"
resource = workspace + "/datasets/{dataset_id}"
reader = Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True))
editor = Depends(workspace_access(Permission.DATASET_UPDATE, lock_for_write=True))
Category = Literal["job", "quality", "pipeline"]


class View(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    query: str = Field(default="", max_length=500)
    sort: str = Field(default="", max_length=150)
    descending: bool = False


class Comment(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


class Tag(BaseModel):
    name: str = Field(min_length=1, max_length=40)


@router.get(workspace + "/library/{collection}", response_model=list[DatasetResponse])
async def library(
    workspace_id: UUID,
    collection: Literal["favorites", "recent"],
    db: DB,
    page: Page,
    current=reader,
):
    model = Favorite if collection == "favorites" else RecentResource
    order = Dataset.name if model is Favorite else RecentResource.visited_at.desc()
    stmt = (
        select(Dataset)
        .join(model)
        .where(Dataset.workspace_id == workspace_id, model.user_id == current.user.id)
    )
    return (
        await db.scalars(stmt.order_by(order, Dataset.id).limit(page.limit).offset(page.offset))
    ).all()


@router.put(resource + "/visit", status_code=204)
async def visit(workspace_id: UUID, dataset_id: UUID, db: DB, current=reader):
    await datasets.get(db, workspace_id, dataset_id)
    await db.execute(
        insert(RecentResource)
        .values(user_id=current.user.id, dataset_id=dataset_id)
        .on_conflict_do_update(
            index_elements=["user_id", "dataset_id"], set_={"visited_at": func.now()}
        )
    )
    await db.commit()


@router.put(resource + "/favorite", status_code=204)
async def favorite(workspace_id: UUID, dataset_id: UUID, db: DB, current=reader):
    await datasets.get(db, workspace_id, dataset_id)
    await db.execute(
        insert(Favorite)
        .values(user_id=current.user.id, dataset_id=dataset_id)
        .on_conflict_do_nothing()
    )
    await db.commit()


@router.delete(resource + "/favorite", status_code=204)
async def unfavorite(workspace_id: UUID, dataset_id: UUID, db: DB, current=reader):
    await datasets.get(db, workspace_id, dataset_id)
    await db.execute(
        delete(Favorite).where(
            Favorite.user_id == current.user.id, Favorite.dataset_id == dataset_id
        )
    )
    await db.commit()


@router.get(resource + "/views", response_model=list[SavedView])
async def list_views(workspace_id: UUID, dataset_id: UUID, db: DB, page: Page, current=reader):
    await datasets.get(db, workspace_id, dataset_id)
    return (
        await db.scalars(
            select(SavedView)
            .where(SavedView.user_id == current.user.id, SavedView.dataset_id == dataset_id)
            .order_by(SavedView.name, SavedView.id)
            .limit(page.limit)
            .offset(page.offset)
        )
    ).all()


@router.post(resource + "/views", response_model=SavedView, status_code=201)
async def save_view(workspace_id: UUID, dataset_id: UUID, data: View, db: DB, current=reader):
    await datasets.get(db, workspace_id, dataset_id)
    if data.sort and data.sort not in {c.name for c in await datasets.columns(db, dataset_id)}:
        raise HTTPException(422, "Unknown sort column")
    row = SavedView(dataset_id=dataset_id, user_id=current.user.id, **data.model_dump())
    db.add(row)
    await db.commit()
    return row


@router.delete(resource + "/views/{view_id}", status_code=204)
async def delete_view(workspace_id: UUID, dataset_id: UUID, view_id: UUID, db: DB, current=reader):
    await datasets.get(db, workspace_id, dataset_id)
    await db.execute(
        delete(SavedView).where(
            SavedView.user_id == current.user.id,
            SavedView.dataset_id == dataset_id,
            SavedView.id == view_id,
        )
    )
    await db.commit()


@router.get(resource + "/tags", response_model=list[str])
async def tags(workspace_id: UUID, dataset_id: UUID, db: DB, current=reader):
    await datasets.get(db, workspace_id, dataset_id)
    return (
        await db.scalars(
            select(DatasetTag.name)
            .where(DatasetTag.dataset_id == dataset_id)
            .order_by(DatasetTag.name)
        )
    ).all()


@router.put(resource + "/tags", status_code=204)
async def add_tag(workspace_id: UUID, dataset_id: UUID, data: Tag, db: DB, current=editor):
    await datasets.get(db, workspace_id, dataset_id)
    await db.execute(
        insert(DatasetTag).values(dataset_id=dataset_id, name=data.name).on_conflict_do_nothing()
    )
    await db.commit()


@router.delete(resource + "/tags", status_code=204)
async def remove_tag(workspace_id: UUID, dataset_id: UUID, name: str, db: DB, current=editor):
    await datasets.get(db, workspace_id, dataset_id)
    await db.execute(
        delete(DatasetTag).where(DatasetTag.dataset_id == dataset_id, DatasetTag.name == name)
    )
    await db.commit()


@router.post(resource + "/duplicate", response_model=DatasetResponse, status_code=201)
async def duplicate_dataset(
    workspace_id: UUID,
    dataset_id: UUID,
    data: DatasetCreate,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_CREATE, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=True)
    schema, rows = await read_table(db, dataset_id)
    output = await datasets.create(db, workspace_id, data.name)
    db.add_all(DatasetColumn(dataset_id=output.id, name=k, kind=v) for k, v in schema.items())
    db.add_all(DraftRecord(dataset_id=output.id, data=r.data) for r in rows)
    db.add(
        Transformation(
            dataset_id=dataset_id,
            output_dataset_id=output.id,
            configuration={"name": data.name, "steps": []},
        )
    )
    await db.commit()
    return output


@router.get(resource + "/reviews/{review_id}/comments", response_model=list[ReviewComment])
async def comments(
    workspace_id: UUID, dataset_id: UUID, review_id: UUID, db: DB, page: Page, current=reader
):
    await datasets.get(db, workspace_id, dataset_id)
    await publication.get_review(db, dataset_id, review_id)
    return (
        await db.scalars(
            select(ReviewComment)
            .where(ReviewComment.review_id == review_id)
            .order_by(ReviewComment.created_at, ReviewComment.id)
            .limit(page.limit)
            .offset(page.offset)
        )
    ).all()


@router.post(
    resource + "/reviews/{review_id}/comments", response_model=ReviewComment, status_code=201
)
async def comment(
    workspace_id: UUID, dataset_id: UUID, review_id: UUID, data: Comment, db: DB, current=editor
):
    await datasets.get(db, workspace_id, dataset_id)
    await publication.get_review(db, dataset_id, review_id)
    row = ReviewComment(review_id=review_id, author_id=current.user.id, body=data.body)
    db.add(row)
    await db.commit()
    return row


@router.get("/users/me/muted-alerts", response_model=list[Category])
async def muted_alerts(db: DB, current: Current):
    return (
        await db.scalars(
            select(NotificationPreference.category).where(
                NotificationPreference.user_id == current.user.id
            )
        )
    ).all()


@router.put("/users/me/muted-alerts", status_code=204)
async def update_muted(categories: set[Category], db: DB, current: Current):
    await lock_users(db, current.user.id)
    await db.execute(
        delete(NotificationPreference).where(NotificationPreference.user_id == current.user.id)
    )
    db.add_all(NotificationPreference(user_id=current.user.id, category=c) for c in categories)
    await db.commit()
