from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from sqlalchemy.orm import defer
from sqlmodel import select

from app.api.dependencies import DB, Page, workspace_access
from app.core.permissions import Permission
from app.models import Job, JobLog
from app.schemas.dataset import Name
from app.schemas.job import (
    ConnectorJob,
    JobResponse,
    LogResponse,
    TransformJob,
    ValidationJob,
)
from app.services import connectors, datasets, imports, jobs

router = APIRouter(prefix="/workspaces/{workspace_id}/jobs", tags=["jobs"])


@router.post("/imports", response_model=JobResponse, status_code=202)
async def queue_file(
    workspace_id: UUID,
    db: DB,
    name: Annotated[Name, Form()],
    file: UploadFile,
    identifier: Annotated[str | None, Form(max_length=150)] = None,
    sheet: Annotated[str | None, Form(max_length=31)] = None,
    current=Depends(workspace_access(Permission.DATASET_CREATE, lock_for_write=True)),
):
    filename = Path(file.filename or "").name
    if not filename or len(filename) > 255 or "\x00" in filename:
        raise HTTPException(422, "Invalid filename")
    content = await file.read(imports.MAX_BYTES + 1)
    if len(content) > imports.MAX_BYTES:
        raise HTTPException(413, "File exceeds import limit")
    return await jobs.enqueue(
        db,
        workspace_id,
        current.user.id,
        "file",
        {"name": name, "filename": filename, "sheet": sheet, "identifier": identifier},
        content,
    )


@router.post("/connectors", response_model=JobResponse, status_code=202)
async def queue_connector(
    workspace_id: UUID,
    db: DB,
    data: ConnectorJob,
    current=Depends(workspace_access(Permission.DATASET_CREATE, lock_for_write=True)),
):
    await connectors.get(db, workspace_id, data.connector_id)
    return await jobs.enqueue(
        db, workspace_id, current.user.id, "connector", data.model_dump(mode="json")
    )


@router.post("/validation", response_model=JobResponse, status_code=202)
async def queue_validation(
    workspace_id: UUID,
    db: DB,
    data: ValidationJob,
    current=Depends(workspace_access(Permission.DATASET_UPDATE, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, data.dataset_id)
    return await jobs.enqueue(
        db, workspace_id, current.user.id, "validation", data.model_dump(mode="json")
    )


@router.post("/transform", response_model=JobResponse, status_code=202)
async def queue_transform(
    workspace_id: UUID,
    db: DB,
    data: TransformJob,
    current=Depends(workspace_access(Permission.DATASET_UPDATE, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, data.dataset_id)
    return await jobs.enqueue(
        db, workspace_id, current.user.id, "transform", data.model_dump(mode="json")
    )


@router.get("", response_model=list[JobResponse], status_code=200)
async def history(
    workspace_id: UUID,
    db: DB,
    page: Page,
    connector_id: UUID | None = None,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    return (
        await db.scalars(
            select(Job)
            .options(defer(Job.content), defer(Job.payload))
            .where(
                Job.workspace_id == workspace_id,
                *(
                    [
                        Job.kind == "connector",
                        Job.payload["connector_id"].astext == str(connector_id),
                    ]
                    if connector_id
                    else []
                ),
            )
            .order_by(Job.created_at.desc(), Job.id)
            .limit(page.limit)
            .offset(page.offset)
        )
    ).all()


@router.get("/{job_id}", response_model=JobResponse, status_code=200)
async def status(
    workspace_id: UUID,
    db: DB,
    job_id: UUID,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    return await jobs.get(db, workspace_id, job_id)


@router.post("/{job_id}/cancel", response_model=JobResponse, status_code=200)
async def cancel(
    workspace_id: UUID,
    db: DB,
    job_id: UUID,
    current=Depends(workspace_access(Permission.JOB_CANCEL, lock_for_write=True)),
):
    return await jobs.cancel(db, workspace_id, job_id, current.user.id)


@router.get("/{job_id}/logs", response_model=list[LogResponse], status_code=200)
async def logs(
    workspace_id: UUID,
    db: DB,
    job_id: UUID,
    page: Page,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    await jobs.get(db, workspace_id, job_id)
    return (
        await db.scalars(
            select(JobLog)
            .where(JobLog.job_id == job_id)
            .order_by(JobLog.created_at, JobLog.id)
            .limit(page.limit)
            .offset(page.offset)
        )
    ).all()
