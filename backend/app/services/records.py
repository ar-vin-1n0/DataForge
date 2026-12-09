from fastapi import HTTPException
from sqlalchemy import String, cast
from sqlmodel import select

from app.models import DeletedRecord, DraftRecord
from app.models.validation_error import ValidationError
from app.services.quality_reports import get_report
from app.services.datasets import columns
from app.services.schema_detection import check


async def find(db, dataset_id, record_id):
    row = await db.scalar(
        select(DraftRecord).where(DraftRecord.dataset_id == dataset_id, DraftRecord.id == record_id)
    )
    if row is None:
        raise HTTPException(404, "Record not found")
    return row


async def write(db, dataset_id, data, row=None):
    check(data, {col.name: col.kind for col in await columns(db, dataset_id)})
    if row is None:
        row = DraftRecord(dataset_id=dataset_id, data=data)
        db.add(row)
    else:
        row.data = {**row.data, **data}
    await db.flush()
    return row


async def page(
    db,
    dataset_id,
    limit,
    offset,
    q=None,
    sort=None,
    descending=False,
    report_id=None,
    issue=None,
    field=None,
    equals=None,
):
    stmt = select(DraftRecord).where(DraftRecord.dataset_id == dataset_id)
    if report_id:
        await get_report(db, dataset_id, report_id)
        errors = select(ValidationError.record_id).where(ValidationError.report_id == report_id)
        if issue:
            errors = errors.where(ValidationError.issues.contains([{"code": issue}]))
        stmt = stmt.where(DraftRecord.id.in_(errors))
    if q:
        stmt = stmt.where(cast(DraftRecord.data, String).icontains(q, autoescape=True))
    if field or sort:
        names = {c.name for c in await columns(db, dataset_id)}
        if any(key not in names for key in (field, sort) if key):
            raise HTTPException(422, "Unknown record column")
    if field and equals is not None:
        stmt = stmt.where(DraftRecord.data[field].astext == equals)
    if sort:
        value = DraftRecord.data[sort]
        stmt = stmt.order_by(value.desc() if descending else value.asc())
    return (
        await db.scalars(
            stmt.order_by(DraftRecord.created_at, DraftRecord.id).limit(limit).offset(offset)
        )
    ).all()


async def matches(db, record_id, expected):
    return await db.scalar(select(DraftRecord.data == expected).where(DraftRecord.id == record_id))


async def trash(db, row):
    from sqlalchemy import func
    from sqlalchemy.dialects.postgresql import insert

    stmt = insert(DeletedRecord).values(id=row.id, dataset_id=row.dataset_id, data=row.data)
    await db.execute(
        stmt.on_conflict_do_update(
            index_elements=["id"], set_={"data": stmt.excluded.data, "deleted_at": func.now()}
        )
    )
    await db.delete(row)
