import csv
import io


def table_rows(rows, *, pad_missing=False):
    header = next(rows, ())
    if (
        not header
        or len(header) > 256
        or any(not isinstance(k, str) or not k.strip() for k in header)
        or len(set(header)) != len(header)
    ):
        raise ValueError("Expected distinct, nonempty column headers")
    for row in rows:
        if pad_missing and len(row) < len(header):
            row = tuple(row) + (None,) * (len(header) - len(row))
        if len(row) != len(header):
            raise ValueError("Row length differs from header")
        yield dict(zip(header, row, strict=True))


def parse_csv(content):
    return table_rows(csv.reader(io.StringIO(content.decode("utf-8-sig"), newline=""), strict=True))
