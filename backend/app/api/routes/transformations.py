from uuid import UUID

from fastapi import APIRouter, Depends
from sqlmodel import select

from app.api.dependencies import DB, Page, workspace_access
from app.core.permissions import Permission
from app.models.transformation import Transformation
from app.schemas.transformation import TransformRequest, TransformResponse
from app.services import datasets
from app.services.transformations.engine import evaluate, transform

router = APIRouter(
    prefix="/workspaces/{workspace_id}/datasets/{dataset_id}/transformations",
    tags=["transformations"],
)


@router.post("", response_model=TransformResponse, status_code=201)
async def execute(
    workspace_id: UUID,
    dataset_id: UUID,
    request: TransformRequest,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_UPDATE, lock_for_write=True)),
):
    return await transform(db, workspace_id, dataset_id, request)


@router.get("", response_model=list[TransformResponse], status_code=200)
async def history(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    page: Page,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=False)
    return (
        await db.scalars(
            select(Transformation)
            .where(Transformation.dataset_id == dataset_id)
            .order_by(Transformation.id)
            .limit(page.limit)
            .offset(page.offset)
        )
    ).all()


@router.post("/preview")
async def preview(
    workspace_id: UUID,
    dataset_id: UUID,
    request: TransformRequest,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_UPDATE, lock_for_write=True)),
):
    schema, rows = await evaluate(db, workspace_id, dataset_id, request)
    return {"columns": schema, "total": len(rows), "records": rows[:25]}
