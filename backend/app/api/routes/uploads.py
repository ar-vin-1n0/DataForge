from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Response, UploadFile
from sqlalchemy.orm import defer
from sqlmodel import select
from starlette.concurrency import run_in_threadpool

from app.api.dependencies import DB, Page, workspace_access
from app.core.permissions import Permission
from app.models import Dataset, Upload
from app.schemas.dataset import (
    Name,
)
from app.schemas.record import RecordResponse
from app.schemas.upload import ConnectorImport, UploadResponse
from app.services import connectors, datasets, imports, records

router = APIRouter(prefix="/workspaces/{workspace_id}/datasets", tags=["ingestion"])


@router.post("/uploads", response_model=UploadResponse, status_code=201)
async def upload(
    workspace_id: UUID,
    name: Annotated[Name, Form()],
    file: UploadFile,
    db: DB,
    identifier: Annotated[str | None, Form(max_length=150)] = None,
    sheet: Annotated[str | None, Form(max_length=31)] = None,
    current=Depends(workspace_access(Permission.DATASET_CREATE, lock_for_write=True)),
):
    filename = Path(file.filename or "").name
    if not filename or len(filename) > 255 or "\x00" in filename:
        raise HTTPException(422, "Invalid filename")
    return await imports.ingest(
        db,
        workspace_id,
        current.user.id,
        name,
        filename,
        await file.read(imports.MAX_BYTES + 1),
        Path(filename).suffix.lower()[1:],
        "file",
        sheet=sheet,
        identifier=identifier,
    )


@router.post("/connectors", response_model=UploadResponse, status_code=201)
async def import_connector(
    workspace_id: UUID,
    data: ConnectorImport,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_CREATE, lock_for_write=True)),
):
    raw, source = await run_in_threadpool(connectors.fetch, workspace_id, data.connector)
    return await imports.ingest(
        db,
        workspace_id,
        current.user.id,
        data.connector,
        data.connector + ".json",
        raw,
        "json",
        source,
    )


@router.get("/uploads", response_model=list[UploadResponse])
async def history(
    workspace_id: UUID,
    db: DB,
    page: Page,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    return (
        await db.scalars(
            select(Upload)
            .options(defer(Upload.content))
            .join(Dataset)
            .where(Dataset.workspace_id == workspace_id)
            .order_by(Upload.created_at.desc(), Upload.id)
            .limit(page.limit)
            .offset(page.offset)
        )
    ).all()


@router.get("/uploads/{upload_id}/file")
async def download(
    workspace_id: UUID,
    upload_id: UUID,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    content = await db.scalar(
        select(Upload.content)
        .join(Dataset)
        .where(Dataset.workspace_id == workspace_id, Upload.id == upload_id)
    )
    if content is None:
        raise HTTPException(404, "Upload not found")
    return Response(
        content,
        media_type="application/octet-stream",
        headers={"Content-Disposition": "attachment", "X-Content-Type-Options": "nosniff"},
    )


@router.get("/{dataset_id}/preview", response_model=list[RecordResponse])
async def preview(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    limit: int = Query(default=20, ge=1, le=100),
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id)
    return await records.page(db, dataset_id, limit, 0)


@router.post("/upload-preview")
async def file_preview(
    workspace_id: UUID,
    file: UploadFile,
    identifier: Annotated[str | None, Form(max_length=150)] = None,
    sheet: Annotated[str | None, Form(max_length=31)] = None,
    current=Depends(workspace_access(Permission.DATASET_CREATE)),
):
    from app.utils.xlsx_parser import sheet_names

    content = await file.read(imports.MAX_BYTES + 1)
    format = Path(file.filename or "").suffix.lower()[1:]
    rows, schema = await run_in_threadpool(imports.parse, content, format, sheet, identifier)
    sheets = await run_in_threadpool(sheet_names, content) if format == "xlsx" else []
    return {"columns": schema, "records": rows[:20], "total": len(rows), "sheets": sheets}
