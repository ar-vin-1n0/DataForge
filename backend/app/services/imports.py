import io
import zipfile
from datetime import date, time

from fastapi import HTTPException
from openpyxl import load_workbook
from starlette.concurrency import run_in_threadpool

from app.models import DatasetColumn, DraftRecord
from app.services import datasets, storage
from app.services.schema_detection import detect, scalar
from app.utils.csv_parser import parse_csv, table_rows
from app.utils.json_parser import parse_json

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 10000


def excel(content):
    stream = io.BytesIO(content)
    with zipfile.ZipFile(stream) as archive:
        if sum(f.file_size for f in archive.infolist()) > 20 * 1024 * 1024:
            raise ValueError("Workbook exceeds expanded size limit")
    book = load_workbook(stream, read_only=True, data_only=True, keep_links=False)
    try:
        sheet = book.worksheets[0]
        if (sheet.max_column or 0) > 256 or (sheet.max_row or 0) > MAX_ROWS + 1:
            raise ValueError("Workbook exceeds table limits")
        sheet.reset_dimensions()
        for row in table_rows(sheet.values, pad_missing=True):
            yield {k: v.isoformat() if isinstance(v, (date, time)) else v for k, v in row.items()}
    finally:
        book.close()


def parse(content, format):
    if len(content) > MAX_BYTES:
        raise HTTPException(413, "Maximum source size is 5 MiB")
    parser = {"csv": parse_csv, "xlsx": excel, "json": parse_json}.get(format)
    if not parser:
        raise HTTPException(415, "Expected CSV, XLSX or JSON")
    try:
        rows = []
        cells = 0
        for row in parser(content):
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


async def ingest(db, workspace_id, actor, name, filename, content, format, source):
    rows, types = await run_in_threadpool(parse, content, format)
    dataset = await datasets.create(db, workspace_id, name)
    db.add_all(DatasetColumn(dataset_id=dataset.id, name=k, kind=v) for k, v in types.items())
    db.add_all(DraftRecord(dataset_id=dataset.id, data=row) for row in rows)
    upload = storage.save(db, dataset.id, actor, filename, source, content, len(rows))
    await db.commit()
    return upload
