import csv
import io
import json

from fastapi import HTTPException, Response
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from starlette.concurrency import run_in_threadpool


def flatten(value):
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return value


def safe_csv(value):
    if isinstance(value, str) and (
        value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n"))
    ):
        return "'" + value
    return value


def render(snapshot, format):
    rows = snapshot.records
    if format == "json":
        return json.dumps(
            [r["data"] for r in rows], ensure_ascii=False
        ).encode(), "application/json"
    columns = list(snapshot.columns)

    def table():
        yield columns
        for row in rows:
            yield [flatten(row["data"].get(k)) for k in columns]

    if format == "csv":
        buf = io.StringIO(newline="")
        writer = csv.writer(buf)
        for row in table():
            writer.writerow([safe_csv(v) for v in row])
        return buf.getvalue().encode("utf-8-sig"), "text/csv"
    # Validate before creating the XLSX streaming writer or its temporary files.
    for row in table():
        for value in row:
            if isinstance(value, str) and (
                len(value) > 32767
                or ILLEGAL_CHARACTERS_RE.search(value)
                or "\ufffe" in value
                or "\uffff" in value
            ):
                raise HTTPException(422, "Cell cannot be represented in XLSX; use JSON")
    book = Workbook(write_only=True)
    sheet = book.create_sheet("Dataset")
    try:
        for row in table():
            cells = []
            for v in row:
                if isinstance(v, int) and len(str(abs(v))) > 15:
                    v = str(v)
                if isinstance(v, str):
                    cell = WriteOnlyCell(sheet, value=v)
                    cell.data_type = "s"
                    cells.append(cell)
                else:
                    cells.append(v)
            sheet.append(cells)
        buf = io.BytesIO()
        book.save(buf)
        return buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    finally:
        book.close()


async def download(snapshot, format):
    body, mime = await run_in_threadpool(render, snapshot, format)
    return Response(
        body,
        media_type=mime,
        headers={
            "Content-Disposition": f'attachment; filename="{snapshot.dataset_id}-v{snapshot.version}.{format}"',
            "Cache-Control": "private, no-store",
        },
    )
