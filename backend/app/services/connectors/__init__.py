"""Only operator-configured, workspace-specific sources may be imported."""

import json
from http.client import HTTPException as HTTPError

import psycopg
from fastapi import HTTPException
from sqlmodel import select

from app.core.config import settings
from app.models import Connector

from . import database, rest_api


def source_config(workspace_id, name):
    try:
        sources = json.loads(settings.ingestion_connectors.get_secret_value())
        source = sources.get(str(workspace_id), {}).get(name)
    except (ValueError, AttributeError):
        raise HTTPException(503, "Invalid connector configuration") from None
    if not source:
        raise HTTPException(404, "Unknown connector")
    return source


def fetch(workspace_id, name):
    source = source_config(workspace_id, name)
    try:
        if source["type"] == "rest":
            return rest_api.fetch(source)
        if source["type"] == "postgres":
            return database.fetch(source)
        raise ValueError()
    except (KeyError, TypeError, ValueError, OSError, HTTPError, psycopg.Error):
        raise HTTPException(502, "Connector could not read the configured source") from None


async def get(db, workspace_id, connector_id):
    item = await db.scalar(
        select(Connector).where(
            Connector.workspace_id == workspace_id, Connector.id == connector_id
        )
    )
    if item is None:
        raise HTTPException(404, "Connector not found")
    return item
