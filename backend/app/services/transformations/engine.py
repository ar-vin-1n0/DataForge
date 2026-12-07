import json

from fastapi import HTTPException
from sqlmodel import select

from app.models import DatasetColumn, DraftRecord
from app.models.transformation import Transformation
from app.services import datasets
from app.services.imports import MAX_ROWS
from app.services.schema_detection import check

from . import aggregation, calculations, cleaning, columns, conversion, filters, joins


async def read_table(db, dataset_id):
    schema = {c.name: c.kind for c in await datasets.columns(db, dataset_id)}
    records = (
        await db.scalars(
            select(DraftRecord)
            .where(DraftRecord.dataset_id == dataset_id)
            .order_by(DraftRecord.created_at, DraftRecord.id)
            .limit(MAX_ROWS + 1)
        )
    ).all()
    if len(records) > MAX_ROWS:
        raise HTTPException(413, "Processing limit is 10,000 records per dataset")
    return schema, records


async def evaluate(db, workspace_id, dataset_id, request, *, checkpoint=None):
    # Draft writers lock their parent dataset. Lock all input datasets in UUID order.
    sources = {dataset_id} | {
        s.other_dataset_id for s in request.steps if s.op in ("join", "merge")
    }
    for source in sorted(sources):
        await datasets.get(db, workspace_id, source, write=True)
    schema, records = await read_table(db, dataset_id)
    rows = [dict(r.data) for r in records]
    handlers = {
        "rename": columns.apply,
        "remove": columns.apply,
        "filter": filters.apply,
        "fill": cleaning.apply,
        "deduplicate": cleaning.apply,
        "convert": conversion.apply,
        "aggregate": aggregation.apply,
        "calculate": calculations.apply,
    }
    for i, step in enumerate(request.steps, 1):
        try:
            if step.op in ("merge", "join"):
                other, items = await read_table(db, step.other_dataset_id)
                rows = joins.apply(schema, rows, step, other, [dict(r.data) for r in items])
            else:
                rows = handlers[step.op](schema, rows, step)
            if len(rows) > MAX_ROWS or len(schema) > 256 or sum(map(len, rows)) > 250000:
                raise ValueError("Result exceeds processing limits")
            byte_count = 0
            for row in rows:
                if i == len(request.steps):
                    check(row, schema)
                byte_count += len(json.dumps(row, ensure_ascii=False, allow_nan=False).encode())
                if byte_count > 16 * 1024 * 1024:
                    raise ValueError("Result exceeds 16 MiB")
        except (ValueError, ArithmeticError, TypeError, HTTPException) as exc:
            raise HTTPException(422, f"Step {i} ({step.op}) failed: {exc}") from exc
        if checkpoint:
            await checkpoint(
                35 + int(50 * i / len(request.steps)), f"Completed transformation step {i}"
            )
    return schema, rows


async def transform(db, workspace_id, dataset_id, request, *, commit=True, checkpoint=None):
    schema, rows = await evaluate(db, workspace_id, dataset_id, request, checkpoint=checkpoint)
    output = await datasets.create(db, workspace_id, request.name)
    db.add_all(DatasetColumn(dataset_id=output.id, name=k, kind=v) for k, v in schema.items())
    db.add_all(DraftRecord(dataset_id=output.id, data=row) for row in rows)
    job = Transformation(
        dataset_id=dataset_id,
        output_dataset_id=output.id,
        configuration=request.model_dump(mode="json"),
    )
    db.add(job)
    if commit:
        await db.commit()
    else:
        await db.flush()
    return job
