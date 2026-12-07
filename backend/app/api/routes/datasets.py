from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import select

from app.api.dependencies import DB, Page, workspace_access
from app.core.permissions import Permission
from app.models import Dataset, DatasetColumn
from app.schemas.dataset import (
    ColumnCreate,
    ColumnResponse,
    DatasetCreate,
    DatasetRename,
    DatasetResponse,
)
from app.services import datasets

router = APIRouter(prefix="/workspaces/{workspace_id}/datasets", tags=["ingestion"])


@router.post("", response_model=DatasetResponse, status_code=201)
async def create(
    workspace_id: UUID,
    data: DatasetCreate,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_CREATE, lock_for_write=True)),
):
    dataset = await datasets.create(db, workspace_id, data.name)
    await db.commit()
    return dataset


@router.get("", response_model=list[DatasetResponse])
async def list_datasets(
    workspace_id: UUID,
    db: DB,
    page: Page,
    order: Literal["oldest", "recent"] = "oldest",
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    return (
        await db.scalars(
            select(Dataset)
            .where(Dataset.workspace_id == workspace_id)
            .order_by(
                Dataset.created_at.desc() if order == "recent" else Dataset.created_at, Dataset.id
            )
            .limit(page.limit)
            .offset(page.offset)
        )
    ).all()


@router.get("/{dataset_id}", response_model=DatasetResponse)
async def get(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    return await datasets.get(db, workspace_id, dataset_id)


@router.patch("/{dataset_id}", response_model=DatasetResponse)
async def rename(
    workspace_id: UUID,
    dataset_id: UUID,
    data: DatasetRename,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_UPDATE, lock_for_write=True)),
):
    item = await datasets.get(db, workspace_id, dataset_id, True)
    if item.name != data.expected_name:
        raise HTTPException(409, "The dataset name changed. Reload before renaming.")
    item.name = data.name
    await db.commit()
    return item


@router.delete("/{dataset_id}", status_code=204)
async def delete(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_DELETE, lock_for_write=True)),
):
    await db.delete(await datasets.get(db, workspace_id, dataset_id, True))
    await db.commit()


@router.get("/{dataset_id}/columns", response_model=list[ColumnResponse])
async def columns(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id)
    return await datasets.columns(db, dataset_id)


@router.post("/{dataset_id}/columns", response_model=ColumnResponse, status_code=201)
async def add_column(
    workspace_id: UUID,
    dataset_id: UUID,
    data: ColumnCreate,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_UPDATE, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, True)
    column = DatasetColumn(dataset_id=dataset_id, **data.model_dump())
    db.add(column)
    await db.commit()
    return column


@router.delete("/{dataset_id}/columns/{column_id}", status_code=204)
async def delete_column(
    workspace_id: UUID,
    dataset_id: UUID,
    column_id: UUID,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_UPDATE, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, True)
    await datasets.remove_column(db, dataset_id, column_id)
    await db.commit()


@router.put("/{dataset_id}/columns/{column_id}", response_model=ColumnResponse)
async def update_column(
    workspace_id: UUID,
    dataset_id: UUID,
    column_id: UUID,
    data: ColumnCreate,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_UPDATE, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, True)
    column = await datasets.update_column(db, dataset_id, column_id, data)
    await db.commit()
    return column
