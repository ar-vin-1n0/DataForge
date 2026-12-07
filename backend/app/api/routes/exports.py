from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.dependencies import DB, workspace_access
from app.core.permissions import Permission
from app.schemas.publication import (
    Format,
)
from app.services import cache, datasets, exports

router = APIRouter(prefix="/workspaces/{workspace_id}/datasets/{dataset_id}", tags=["publishing"])


@router.get("/versions/{version}/export", status_code=200)
async def export_version(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    version: int,
    format: Format,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=False)
    return await exports.download(await cache.published(db, dataset_id, version), format)
