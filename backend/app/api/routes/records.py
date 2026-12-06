from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.dependencies import DB, Page, workspace_access
from app.core.permissions import Permission
from app.schemas.record import RecordResponse, RecordWrite
from app.services import datasets, records

router = APIRouter(prefix="/workspaces/{workspace_id}/datasets", tags=["ingestion"])


@router.get("/{dataset_id}/records", response_model=list[RecordResponse])
async def list_records(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    page: Page,
    q: str | None = None,
    sort: str | None = None,
    descending: bool = False,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id)
    return await records.page(db, dataset_id, page.limit, page.offset, q, sort, descending)


@router.get("/{dataset_id}/records/{record_id}", response_model=RecordResponse)
async def get_record(
    workspace_id: UUID,
    dataset_id: UUID,
    record_id: UUID,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id)
    return await records.find(db, dataset_id, record_id)


@router.post("/{dataset_id}/records", response_model=RecordResponse, status_code=201)
async def create_record(
    workspace_id: UUID,
    dataset_id: UUID,
    data: RecordWrite,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_UPDATE, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, True)
    row = await records.write(db, dataset_id, data.data)
    await db.commit()
    return row


@router.patch("/{dataset_id}/records/{record_id}", response_model=RecordResponse)
async def edit_record(
    workspace_id: UUID,
    dataset_id: UUID,
    record_id: UUID,
    data: RecordWrite,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_UPDATE, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, True)
    row = await records.find(db, dataset_id, record_id)
    await records.write(db, dataset_id, data.data, row)
    await db.commit()
    return row


@router.delete("/{dataset_id}/records/{record_id}", status_code=204)
async def delete_record(
    workspace_id: UUID,
    dataset_id: UUID,
    record_id: UUID,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_UPDATE, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, True)
    await db.delete(await records.find(db, dataset_id, record_id))
    await db.commit()
