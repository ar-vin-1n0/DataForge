from sqlmodel import select

from app.models.version_record import VersionRecord
from app.services.versions import get


async def compare(db, dataset_id, before, after):
    first = await get(db, dataset_id, before, metadata_only=True)
    second = await get(db, dataset_id, after, metadata_only=True)

    def rows(version):
        return (
            select(VersionRecord.record_id, VersionRecord.data)
            .where(VersionRecord.version_id == version.id)
            .subquery()
        )

    left, right = rows(first), rows(second)
    stmt = (
        select(left.c.record_id, right.c.record_id)
        .select_from(left.join(right, left.c.record_id == right.c.record_id, full=True))
        .where(left.c.data.is_distinct_from(right.c.data))
    )
    result = {"added": [], "removed": [], "modified": [], "columns": {}}
    for old, new in await db.execute(stmt):
        category = "added" if old is None else "removed" if new is None else "modified"
        result[category].append(old or new)
    for key in ("added", "removed", "modified"):
        result[key].sort()
    for name in first.columns.keys() | second.columns:
        if first.columns.get(name) != second.columns.get(name):
            result["columns"][name] = {
                "before": first.columns.get(name),
                "after": second.columns.get(name),
            }
    return result
