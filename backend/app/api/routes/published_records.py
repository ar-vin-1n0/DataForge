from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.security import APIKeyHeader

from app.api.dependencies import DB, Cache, Page
from app.schemas.publication import (
    Format,
    PublishedPage,
)
from app.services import api_keys, cache, exports

router = APIRouter(prefix="/published/datasets/{dataset_id}", tags=["external applications"])
Key = Annotated[str | None, Depends(APIKeyHeader(name="X-API-Key", auto_error=False))]


@router.get("/records", response_model=PublishedPage)
async def published_records(
    dataset_id: UUID,
    key: Key,
    db: DB,
    redis: Cache,
    page: Page,
    version: int | None = Query(default=None, ge=1),
):
    await api_keys.authorize(db, dataset_id, key, "records:read")
    return await cache.page(db, redis, dataset_id, version, page.limit, page.offset)


@router.get("/export")
async def export(
    dataset_id: UUID,
    format: Format,
    key: Key,
    db: DB,
    version: int | None = Query(default=None, ge=1),
):
    await api_keys.authorize(db, dataset_id, key, "exports:read")
    return await exports.download(await cache.published(db, dataset_id, version), format)
