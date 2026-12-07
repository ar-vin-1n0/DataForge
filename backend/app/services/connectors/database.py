"""Only operator-configured, workspace-specific sources may be imported."""

import psycopg
from fastapi import HTTPException
from psycopg import sql

from app.services.imports import MAX_BYTES, MAX_ROWS


def fetch(source):
    with psycopg.connect(
        source["dsn"],
        connect_timeout=5,
        options="-c statement_timeout=8000 -c default_transaction_read_only=on",
    ) as conn:
        table = sql.Identifier(source.get("schema", "public"), source["table"])
        stmt = sql.SQL("SELECT row_to_json(t)::text FROM {} AS t LIMIT %s").format(table)
        data = bytearray(b"[")
        with conn.cursor(name="ingest") as cur:
            cur.itersize = 1
            cur.execute(stmt, (MAX_ROWS + 1,))
            for i, (row,) in enumerate(cur):
                data.extend((b"," if i else b"") + row.encode())
                if i >= MAX_ROWS or len(data) >= MAX_BYTES:
                    raise HTTPException(413, "Database source exceeds import limits")
        return bytes(data) + b"]", "postgres"
