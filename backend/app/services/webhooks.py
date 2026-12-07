import hashlib
import hmac
import json
import time
from datetime import UTC, datetime, timedelta
from http.client import HTTPException as TransportError
from http.client import HTTPSConnection
from urllib.parse import urlsplit

from fastapi import HTTPException
from sqlmodel import select
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.database.connection import AsyncSessionLocal
from app.models import (
    Dataset,
    Organization,
    OutboxEvent,
    Webhook,
    WebhookDelivery,
    Workspace,
)
from app.tasks.celery_app import celery, run_async


def destination(workspace_id, name):
    try:
        config = json.loads(settings.webhook_destinations.get_secret_value())[str(workspace_id)][
            name
        ]
        url = urlsplit(config["url"])
        secret = config["secret"]
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username
            or url.password
            or url.fragment
            or not isinstance(secret, str)
            or len(secret) < 32
        ):
            raise ValueError()
        return url, secret
    except (KeyError, TypeError, ValueError):
        raise HTTPException(422, "Unknown or invalid webhook destination") from None


def send(url, secret, event_id, payload):
    body = json.dumps(
        {"id": str(event_id), **payload}, separators=(",", ":"), sort_keys=True
    ).encode()
    timestamp = str(int(time.time()))
    signature = hmac.new(
        secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256
    ).hexdigest()
    conn = HTTPSConnection(url.hostname, url.port, timeout=5)
    try:
        conn.request(
            "POST",
            (url.path or "/") + ("?" + url.query if url.query else ""),
            body=body,
            headers={
                "Content-Type": "application/json",
                "X-DataForge-Timestamp": timestamp,
                "X-DataForge-Signature": "sha256=" + signature,
                "Idempotency-Key": str(event_id),
            },
        )
        return conn.getresponse().status
    finally:
        conn.close()


async def deliver_one(db):
    item = await db.scalar(
        select(WebhookDelivery)
        .where(
            WebhookDelivery.status == "pending", WebhookDelivery.next_attempt <= datetime.now(UTC)
        )
        .order_by(WebhookDelivery.next_attempt, WebhookDelivery.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if item is None:
        return False
    hook = await db.get(Webhook, item.webhook_id)
    workspace_id = await db.scalar(
        select(Workspace.id)
        .join(Dataset, Dataset.workspace_id == Workspace.id)
        .join(Organization, Organization.id == Workspace.organization_id)
        .where(Dataset.id == hook.dataset_id, Organization.is_active)
    )
    if not hook.enabled or workspace_id is None:
        item.status = "skipped"
        return True
    event = await db.get(OutboxEvent, item.event_id)
    item.attempts += 1
    try:
        url, secret = destination(workspace_id, hook.destination)
        item.http_status = await run_in_threadpool(send, url, secret, event.id, event.payload)
    except (OSError, TransportError, ValueError, HTTPException):
        item.http_status = None
    if item.http_status is not None and 200 <= item.http_status < 300:
        item.status = "delivered"
    elif item.attempts >= 6:
        item.status = "failed"
    else:
        item.next_attempt = datetime.now(UTC) + timedelta(seconds=15 * 2 ** (item.attempts - 1))
    return True


async def drain():
    for _ in range(25):
        async with AsyncSessionLocal.begin() as db:
            if not await deliver_one(db):
                break


@celery.task(name="dataforge.webhooks")
def deliver_task():
    run_async(drain())
