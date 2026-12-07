import io
import zipfile
from datetime import date, time

from openpyxl import load_workbook

from app.utils.csv_parser import table_rows

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 10000


def open_workbook(content):
    stream = io.BytesIO(content)
    with zipfile.ZipFile(stream) as archive:
        if sum(f.file_size for f in archive.infolist()) > 20 * 1024 * 1024:
            raise ValueError("Workbook exceeds expanded size limit")
    return load_workbook(stream, read_only=True, data_only=True, keep_links=False)


def sheet_names(content):
    book = open_workbook(content)
    try:
        return [sheet.title for sheet in book.worksheets]
    finally:
        book.close()


def excel(content, sheet_name=None):
    book = open_workbook(content)
    try:
        sheet = book[sheet_name] if sheet_name else book.worksheets[0]
        if (sheet.max_column or 0) > 256 or (sheet.max_row or 0) > MAX_ROWS + 1:
            raise ValueError("Workbook exceeds table limits")
        sheet.reset_dimensions()
        for row in table_rows(sheet.values, pad_missing=True):
            yield {k: v.isoformat() if isinstance(v, (date, time)) else v for k, v in row.items()}
    finally:
        book.close()
