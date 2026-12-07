from fastapi import HTTPException
from sqlalchemy import String, cast, delete, func, update
from sqlmodel import select

from app.models import Dataset, DatasetColumn, DraftRecord, ValidationRule
from app.services.schema_detection import check


async def get(db, workspace_id, dataset_id, write=False):
    query = select(Dataset).where(Dataset.id == dataset_id, Dataset.workspace_id == workspace_id)
    if write:
        query = query.with_for_update()
    dataset = await db.scalar(query)
    if dataset is None:
        raise HTTPException(404, "Dataset not found")
    return dataset


async def create(db, workspace_id, name):
    dataset = Dataset(name=name, workspace_id=workspace_id)
    db.add(dataset)
    await db.flush()
    return dataset


async def columns(db, dataset_id):
    return (
        await db.scalars(
            select(DatasetColumn)
            .where(DatasetColumn.dataset_id == dataset_id)
            .order_by(DatasetColumn.name)
        )
    ).all()


async def get_column(db, dataset_id, column_id):
    column = await db.scalar(
        select(DatasetColumn).where(
            DatasetColumn.dataset_id == dataset_id, DatasetColumn.id == column_id
        )
    )
    if column is None:
        raise HTTPException(404, "Column not found")
    return column


async def remove_column(db, dataset_id, column_id):
    column = await get_column(db, dataset_id, column_id)
    await db.execute(
        update(DraftRecord)
        .where(DraftRecord.dataset_id == dataset_id)
        .values(data=DraftRecord.data.op("-")(column.name))
    )
    await db.execute(
        delete(ValidationRule).where(
            ValidationRule.dataset_id == dataset_id,
            ValidationRule.definition["column"].astext == column.name,
        )
    )
    await db.delete(column)


async def update_column(db, dataset_id, column_id, definition):
    column = await get_column(db, dataset_id, column_id)
    key = column.name
    affected = (DraftRecord.dataset_id == dataset_id, DraftRecord.data.has_key(key))
    if definition.kind != column.kind:
        values = await db.stream_scalars(select(DraftRecord.data[key]).where(*affected))
        try:
            async for value in values:
                check({key: value}, {key: definition.kind})
        finally:
            await values.close()
    if definition.name != key:
        rules = await db.scalars(
            select(ValidationRule).where(
                ValidationRule.dataset_id == dataset_id,
                ValidationRule.definition["column"].astext == key,
            )
        )
        for rule in rules:
            rule.definition = {**rule.definition, "column": definition.name}
        renamed = (DraftRecord.data.op("-")(key)).op("||")(
            func.jsonb_build_object(cast(definition.name, String), DraftRecord.data[key])
        )
        await db.execute(update(DraftRecord).where(*affected).values(data=renamed))
    column.name, column.kind = definition.name, definition.kind
    await db.flush()
    return column
