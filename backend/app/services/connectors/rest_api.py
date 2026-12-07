"""Only operator-configured, workspace-specific sources may be imported."""

from http.client import HTTPSConnection
from urllib.parse import urlsplit

from app.services.imports import MAX_BYTES


def fetch(source):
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
