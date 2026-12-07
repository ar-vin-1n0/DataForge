"""Only operator-configured, workspace-specific sources may be imported."""

import json
from http.client import HTTPException as HTTPError
from http.client import HTTPSConnection
from urllib.parse import urlsplit

import psycopg
from fastapi import HTTPException
from psycopg import sql

from app.core.config import settings
from app.services.imports import MAX_BYTES, MAX_ROWS


def fetch(workspace_id, name):
    try:
        sources = json.loads(settings.ingestion_connectors.get_secret_value())
        source = sources.get(str(workspace_id), {}).get(name)
    except (ValueError, AttributeError):
        raise HTTPException(503, "Invalid connector configuration") from None
    if not source:
        raise HTTPException(404, "Unknown connector")
    try:
        if source["type"] == "rest":
            url = urlsplit(source["url"])
            if url.scheme != "https" or not url.hostname or url.username or url.password:
                raise ValueError()
            conn = HTTPSConnection(url.hostname, url.port, timeout=8)
            try:
                path = url.path or "/"
                conn.request(
                    "GET",
                    path + ("?" + url.query if url.query else ""),
                    headers=source.get("headers", {}),
                )
                res = conn.getresponse()
                if res.status != 200:
                    raise ValueError()
                data = res.read(MAX_BYTES + 1)
            finally:
                conn.close()
            return data, "rest"
        if source["type"] != "postgres":
            raise ValueError()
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
    except (KeyError, TypeError, ValueError, OSError, HTTPError, psycopg.Error):
        raise HTTPException(502, "Connector could not read the configured source") from None
