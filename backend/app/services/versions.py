from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import defer
from sqlmodel import select

from app.models.dataset_version import DatasetVersion
from app.services.datasets import columns


async def get(db, dataset_id, number, *, metadata_only=False):
    query = select(DatasetVersion).where(
        DatasetVersion.dataset_id == dataset_id, DatasetVersion.version == number
    )
    if metadata_only:
        query = query.options(defer(DatasetVersion.records))
    version = await db.scalar(query)
    if version is None:
        raise HTTPException(404, "Version not found")
    return version


async def history(db, dataset_id, page):
    return (
        await db.scalars(
            select(DatasetVersion)
            .options(defer(DatasetVersion.records))
            .where(DatasetVersion.dataset_id == dataset_id)
            .order_by(DatasetVersion.version.desc())
            .limit(page.limit)
            .offset(page.offset)
        )
    ).all()


async def state(db, dataset_id):
    latest = await db.scalar(
        select(DatasetVersion)
        .options(defer(DatasetVersion.records))
        .where(DatasetVersion.dataset_id == dataset_id)
        .order_by(DatasetVersion.version.desc())
        .limit(1)
    )
    if latest is None:
        return {"state": "draft", "latest_version": None}
    schema = {c.name: c.kind for c in await columns(db, dataset_id)}
    matches = schema == latest.columns and not await db.scalar(
        text("""
        SELECT EXISTS(SELECT 1 FROM
          (SELECT id,data FROM draft_records WHERE dataset_id=:dataset) draft
          FULL JOIN (SELECT record_id,data FROM version_records WHERE version_id=:version) published
          ON draft.id=published.record_id WHERE draft.data IS DISTINCT FROM published.data)
    """),
        {"dataset": dataset_id, "version": latest.id},
    )
    return {"state": "published" if matches else "draft", "latest_version": latest.version}
