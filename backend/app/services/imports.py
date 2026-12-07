from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool

from app.models import DatasetColumn, DraftRecord
from app.services import analytics, audit, datasets, storage
from app.services.schema_detection import detect, scalar
from app.utils.csv_parser import parse_csv
from app.utils.json_parser import parse_json
from app.utils.xlsx_parser import excel

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 10000


def parse(content, format, sheet=None):
    if len(content) > MAX_BYTES:
        raise HTTPException(413, "Maximum source size is 5 MiB")
    parser = {"csv": parse_csv, "xlsx": excel, "json": parse_json}.get(format)
    if not parser:
        raise HTTPException(415, "Expected CSV, XLSX or JSON")
    try:
        rows = []
        cells = 0
        for row in excel(content, sheet) if format == "xlsx" else parser(content):
            if not isinstance(row, dict):
                raise ValueError("Expected record objects")
            cells += len(row)
            if len(rows) >= MAX_ROWS or cells > 250000:
                raise HTTPException(413, "Import exceeds table limits")
            rows.append({k: scalar(v) for k, v in row.items()} if format == "csv" else row)
        return rows, detect(rows)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(422, "Invalid source or unsupported table structure") from exc


async def ingest(
    db,
    workspace_id,
    actor,
    name,
    filename,
    content,
    format,
    source,
    *,
    sheet=None,
    commit=True,
    checkpoint=None,
):
    rows, types = await run_in_threadpool(parse, content, format, sheet)
    if checkpoint:
        await checkpoint(65, "Source parsed and schema detected")
    dataset = await datasets.create(db, workspace_id, name)
    db.add_all(DatasetColumn(dataset_id=dataset.id, name=k, kind=v) for k, v in types.items())
    db.add_all(DraftRecord(dataset_id=dataset.id, data=row) for row in rows)
    upload = storage.save(db, dataset.id, actor, filename, source, content, len(rows))
    await analytics.increment(db, workspace_id, "ingest.rows", len(rows))
    audit.record(db, workspace_id, actor, "dataset.imported", dataset.id)
    if commit:
        await db.commit()
    else:
        await db.flush()
    return upload
