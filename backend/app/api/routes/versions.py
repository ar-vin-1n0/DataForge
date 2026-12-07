from uuid import UUID

from fastapi import APIRouter, Depends
from sqlmodel import select

from app.api.dependencies import DB, Page, workspace_access
from app.core.permissions import Permission
from app.models import ChangeHistory
from app.schemas.version import (
    Change,
    DatasetState,
    LineageEdge,
    VersionDiff,
    VersionResponse,
    VersionSummary,
)
from app.services import (
    datasets,
    diff,
    lineage,
    publication,
    restore,
    versions,
)

router = APIRouter(
    prefix="/workspaces/{workspace_id}/datasets/{dataset_id}", tags=["version control"]
)


@router.post("/versions", response_model=VersionSummary, status_code=201)
async def publish(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_PUBLISH, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=True)
    return await publication.publish(db, dataset_id, current.user.id)


@router.get("/versions", response_model=list[VersionSummary])
async def history(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    page: Page,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=False)
    return await versions.history(db, dataset_id, page)


@router.get("/versions/compare", response_model=VersionDiff)
async def compare(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    before: int,
    after: int,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=False)
    return await diff.compare(db, dataset_id, before, after)


@router.get("/versions/{number}", response_model=VersionResponse)
async def get_version(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    number: int,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=False)
    return await versions.get(db, dataset_id, number)


@router.post("/versions/{number}/restore", status_code=204)
async def restore_draft(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    number: int,
    current=Depends(workspace_access(Permission.DATASET_UPDATE, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=True)
    await restore.restore(db, dataset_id, number)


@router.get("/state", response_model=DatasetState)
async def state(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=True)
    return await versions.state(db, dataset_id)


@router.get("/lineage", response_model=list[LineageEdge])
async def ancestors(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=False)
    return await lineage.ancestors(db, workspace_id, dataset_id)


@router.get("/changes", response_model=list[Change])
async def changes(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    page: Page,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=False)
    return (
        await db.scalars(
            select(ChangeHistory)
            .where(ChangeHistory.dataset_id == dataset_id)
            .order_by(ChangeHistory.created_at.desc(), ChangeHistory.id)
            .limit(page.limit)
            .offset(page.offset)
        )
    ).all()
