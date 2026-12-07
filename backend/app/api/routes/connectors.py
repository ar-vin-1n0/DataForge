from uuid import UUID

from fastapi import APIRouter, Depends
from sqlmodel import select

from app.api.dependencies import DB, Page, workspace_access
from app.core.permissions import Permission
from app.models import Connector
from app.schemas.job import (
    ConnectorConfig,
    ConnectorResponse,
)
from app.services import connectors

router = APIRouter(prefix="/workspaces/{workspace_id}/connectors", tags=["connectors"])


@router.post("", response_model=ConnectorResponse, status_code=201)
async def create(
    workspace_id: UUID,
    db: DB,
    data: ConnectorConfig,
    current=Depends(workspace_access(Permission.WORKSPACE_UPDATE, lock_for_write=True)),
):
    connectors.source_config(workspace_id, data.source)
    item = Connector(workspace_id=workspace_id, **data.model_dump())
    db.add(item)
    await db.commit()
    return item


@router.put("/{connector_id}", response_model=ConnectorResponse, status_code=200)
async def update(
    workspace_id: UUID,
    db: DB,
    connector_id: UUID,
    data: ConnectorConfig,
    current=Depends(workspace_access(Permission.WORKSPACE_UPDATE, lock_for_write=True)),
):
    item = await connectors.get(db, workspace_id, connector_id)
    connectors.source_config(workspace_id, data.source)
    item.name, item.source = data.name, data.source
    await db.commit()
    return item


@router.get("", response_model=list[ConnectorResponse], status_code=200)
async def list_connectors(
    workspace_id: UUID,
    db: DB,
    page: Page,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    return (
        await db.scalars(
            select(Connector)
            .where(Connector.workspace_id == workspace_id)
            .order_by(Connector.name)
            .limit(page.limit)
            .offset(page.offset)
        )
    ).all()


@router.delete("/{connector_id}", status_code=204)
async def remove(
    workspace_id: UUID,
    db: DB,
    connector_id: UUID,
    current=Depends(workspace_access(Permission.WORKSPACE_UPDATE, lock_for_write=True)),
):
    await db.delete(await connectors.get(db, workspace_id, connector_id))
    await db.commit()
