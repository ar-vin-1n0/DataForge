from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import select

from app.api.dependencies import DB, Page, workspace_access
from app.core.permissions import Permission
from app.models import DeletedRecord, DraftRecord
from app.schemas.record import BatchChange, RecordEdit, RecordResponse, RecordWrite
from app.services import datasets, records
from app.services.schema_detection import check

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
    report_id: UUID | None = None,
    issue: str | None = None,
    issue_column: str | None = None,
    rule_id: UUID | None = None,
    field: str | None = None,
    equals: str | None = None,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id)
    facet = {
        key: value
        for key, value in {
            "code": issue,
            "column": issue_column,
            "rule_id": str(rule_id) if rule_id else None,
        }.items()
        if value
    }
    return await records.page(
        db,
        dataset_id,
        page.limit,
        page.offset,
        q,
        sort,
        descending,
        report_id=report_id,
        facet=facet,
        field=field,
        equals=equals,
    )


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
    data: RecordEdit,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_UPDATE, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, True)
    row = await records.find(db, dataset_id, record_id)
    if data.expected is not None and not await records.matches(db, row.id, data.expected):
        raise HTTPException(409, "This record changed. Reload it before saving.")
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
    await records.trash(db, await records.find(db, dataset_id, record_id))
    await db.commit()


@router.post("/{dataset_id}/record-batch", status_code=204)
async def change_batch(
    workspace_id: UUID,
    dataset_id: UUID,
    data: BatchChange,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_UPDATE, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, True)
    if data.action == "edit" and not data.data:
        raise HTTPException(422, "Supply fields to edit")
    if len({r.id for r in data.records}) != len(data.records):
        raise HTTPException(422, "Record IDs must be unique")
    for change in data.records:
        row = await records.find(db, dataset_id, change.id)
        if not await records.matches(db, row.id, change.expected):
            raise HTTPException(
                409, "One or more records changed. Reload before applying this batch."
            )
        if data.action == "delete":
            await records.trash(db, row)
        else:
            await records.write(db, dataset_id, data.data, row)
    await db.commit()


@router.get("/{dataset_id}/record-trash", response_model=list[DeletedRecord])
async def trash_items(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    page: Page,
    current=Depends(workspace_access(Permission.DATASET_UPDATE, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id)
    return (
        await db.scalars(
            select(DeletedRecord)
            .where(DeletedRecord.dataset_id == dataset_id)
            .order_by(DeletedRecord.deleted_at.desc(), DeletedRecord.id)
            .limit(page.limit)
            .offset(page.offset)
        )
    ).all()


@router.post("/{dataset_id}/record-trash/{record_id}/restore", response_model=RecordResponse)
async def restore_item(
    workspace_id: UUID,
    dataset_id: UUID,
    record_id: UUID,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_UPDATE, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, True)
    item = await db.scalar(
        select(DeletedRecord).where(
            DeletedRecord.dataset_id == dataset_id, DeletedRecord.id == record_id
        )
    )
    if item is None:
        raise HTTPException(404, "Deleted record not found")
    if await db.get(DraftRecord, record_id):
        raise HTTPException(409, "The draft already contains this record")
    check(item.data, {c.name: c.kind for c in await datasets.columns(db, dataset_id)})
    row = DraftRecord(id=record_id, dataset_id=dataset_id, data=item.data)
    db.add(row)
    await db.delete(item)
    await db.commit()
    return row
