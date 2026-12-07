from sqlmodel import select

from app.models import Dataset, DatasetLineage


async def ancestors(db, workspace_id, dataset_id):
    edges = (
        select(DatasetLineage)
        .join(Dataset, Dataset.id == DatasetLineage.dataset_id)
        .where(Dataset.workspace_id == workspace_id)
    )
    frontier = {dataset_id}
    seen = set()
    result = []
    while frontier:
        rows = (await db.scalars(edges.where(DatasetLineage.dataset_id.in_(frontier)))).all()
        result.extend(rows)
        seen.update(frontier)
        frontier = {r.source_id for r in rows} - seen
    return result
