from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import select

from app.api.dependencies import DB, Page, workspace_access
from app.core.permissions import Permission
from app.models import ApiKey
from app.schemas.publication import (
    KeyCreate,
    KeyInfo,
    KeyIssued,
)
from app.services import api_keys, datasets

router = APIRouter(prefix="/workspaces/{workspace_id}/datasets/{dataset_id}", tags=["publishing"])


@router.post("/api-keys", response_model=KeyIssued, status_code=201)
async def issue(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    data: KeyCreate,
    current=Depends(workspace_access(Permission.DATASET_PUBLISH, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=False)
    return await api_keys.issue(db, dataset_id, current.user.id, data)


@router.get("/api-keys", response_model=list[KeyInfo], status_code=200)
async def keys(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    page: Page,
    current=Depends(workspace_access(Permission.DATASET_PUBLISH, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=False)
    return (
        await db.scalars(
            select(ApiKey)
            .where(ApiKey.dataset_id == dataset_id)
            .order_by(ApiKey.created_at.desc(), ApiKey.id)
            .limit(page.limit)
            .offset(page.offset)
        )
    ).all()


@router.delete("/api-keys/{key_id}", status_code=204)
async def revoke(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    key_id: UUID,
    current=Depends(workspace_access(Permission.DATASET_PUBLISH, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=False)
    key = await db.scalar(
        select(ApiKey).where(ApiKey.dataset_id == dataset_id, ApiKey.id == key_id)
    )
    if key is None:
        raise HTTPException(404, "Key not found")
    key.revoked = True
    await db.commit()
