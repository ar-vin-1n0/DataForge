from uuid import UUID

from fastapi import HTTPException
from kombu.exceptions import OperationalError
from sqlalchemy import text
from sqlmodel import select
from starlette.concurrency import run_in_threadpool

from app.core.permissions import Permission, has_workspace_permission
from app.database.connection import AsyncSessionLocal
from app.models import Job, JobLog
from app.services import audit, pipeline_engine
from app.services.notifications import alerts
from app.tasks import imports, transformations, validation
from app.tasks.celery_app import celery

TASK = {
    "pipeline": "pipeline",
    "file": "import",
    "connector": "import",
    "validation": "validation",
    "transform": "transform",
}
HANDLERS = {
    "pipeline": pipeline_engine.perform,
    "file": imports.perform,
    "connector": imports.perform,
    "validation": validation.perform,
    "transform": transformations.perform,
}
ACTIVE = ("queued", "running")
MAX_ATTEMPTS = 3


def max_attempts(job):
    return job.payload["definition"]["max_attempts"] if job.kind == "pipeline" else MAX_ATTEMPTS


def log(db, job, message):
    db.add(JobLog(job_id=job.id, attempt=job.attempt, message=message))


async def get(db, wid, jid, lock=False):
    stmt = select(Job).where(Job.id == jid, Job.workspace_id == wid)
    if lock:
        stmt = stmt.with_for_update()
    job = await db.scalar(stmt)
    if job is None:
        raise HTTPException(404, "Job not found")
    return job


async def dispatch(jid, kind):
    try:
        await run_in_threadpool(
            celery.send_task, "dataforge." + TASK[kind], args=[str(jid)], retry=False
        )
    except (OperationalError, OSError):
        pass  # The durable queued row will be dispatched by the recovery schedule.


async def enqueue(db, wid, actor, kind, payload, content=None):
    job = Job(workspace_id=wid, created_by=actor, kind=kind, payload=payload, content=content)
    db.add(job)
    await db.flush()
    log(db, job, "Queued")
    await db.commit()
    await dispatch(job.id, kind)
    return job


async def cancel(db, wid, jid, actor_id=None):
    job = await get(db, wid, jid, True)
    if job.status == "cancelled":
        return job
    if job.status not in ACTIVE:
        raise HTTPException(409, "Job already finished")
    job.status = "cancelled"
    job.content = None
    audit.record(db, wid, actor_id, "job.cancelled", job.id)
    log(db, job, "Cancelled")
    await db.commit()
    return job


async def try_lock(db, jid):
    return await db.scalar(
        text("SELECT pg_try_advisory_xact_lock(hashtextextended(:key,0))"),
        {"key": "dataforge.job." + str(jid)},
    )


async def claim(jid):
    async with AsyncSessionLocal.begin() as db:
        job = await db.get(Job, jid, with_for_update=True)
        if job is None or job.status not in ACTIVE:
            return False
        if job.attempt >= max_attempts(job):
            job.status = "failed"
            job.content = None
            await alerts.terminal(db, job)
            log(db, job, "Recovery attempts exhausted")
            return False
        job.attempt += 1
        job.status = "running"
        job.progress = 10
        log(db, job, "Started attempt")
        return job.attempt


async def execute_job(raw_id):
    jid = UUID(raw_id)
    async with AsyncSessionLocal() as db:
        if not await try_lock(db, jid):
            return
        attempt = await claim(jid)
        if not attempt:
            return
        try:
            job = await db.get(Job, jid)
            perm = (
                Permission.DATASET_CREATE
                if job.kind in ("file", "connector")
                else Permission.DATASET_UPDATE
            )
            if job.kind == "pipeline":
                perm = Permission.PIPELINE_EXECUTE
            if not await has_workspace_permission(
                db, job.created_by, job.workspace_id, perm, lock_for_write=True
            ):
                raise HTTPException(403, "Workspace permission required")

            async def checkpoint(percent, message):
                async with AsyncSessionLocal.begin() as status_db:
                    status = await status_db.get(Job, jid, with_for_update=True)
                    if status is None or status.status != "running":
                        raise HTTPException(409, "Job cancelled")
                    status.progress = percent
                    log(status_db, status, message)

            await checkpoint(35, "Processing " + job.kind)
            result = await HANDLERS[job.kind](db, job, checkpoint)
            # Lock the status only at completion so cancellation can win during work.
            job = await db.get(Job, jid, with_for_update=True, populate_existing=True)
            if job.status != "running":
                await db.rollback()
                return
            job.status = "succeeded"
            job.result_id = result.id
            job.progress = 100
            job.content = None
            await alerts.terminal(db, job)
            log(db, job, "Completed")
            await db.commit()
        except Exception as exc:
            # A redelivery can claim the job after rollback. Only change this attempt.
            await db.rollback()
            async with AsyncSessionLocal.begin() as status_db:
                status = await status_db.get(Job, jid, with_for_update=True)
                if status is None or status.status != "running" or status.attempt != attempt:
                    return
                permanent = isinstance(exc, HTTPException) and exc.status_code < 500
                status.status = (
                    "failed" if permanent or attempt >= max_attempts(status) else "queued"
                )
                if status.status == "failed":
                    status.content = None
                    await alerts.terminal(status_db, status)
                log(
                    status_db,
                    status,
                    ("Failed" if status.status == "failed" else "Retry scheduled")
                    + " ("
                    + (
                        str(exc.status_code)
                        if isinstance(exc, HTTPException)
                        else type(exc).__name__
                    )
                    + ")",
                )
