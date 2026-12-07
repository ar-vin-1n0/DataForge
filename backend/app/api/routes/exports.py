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


@router.get("/draft/export")
async def export_draft(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    format: Format,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    from types import SimpleNamespace

    from fastapi import Response
    from starlette.concurrency import run_in_threadpool

    from app.services.transformations.engine import read_table

    await datasets.get(db, workspace_id, dataset_id, write=True)
    schema, rows = await read_table(db, dataset_id)
    table = SimpleNamespace(columns=schema, records=[{"data": r.data} for r in rows])
    body, mime = await run_in_threadpool(exports.render, table, format)
    return Response(
        body,
        media_type=mime,
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": f'attachment; filename="{dataset_id}-draft.{format}"',
        },
    )
