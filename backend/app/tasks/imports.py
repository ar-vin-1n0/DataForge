from pathlib import Path

from starlette.concurrency import run_in_threadpool

from app.services import connectors, imports
from app.tasks.celery_app import celery, run_async


async def perform(db, job, checkpoint):
    p = job.payload
    if job.kind == "connector":
        from uuid import UUID

        config = await connectors.get(db, job.workspace_id, UUID(p["connector_id"]))
        raw, kind = await run_in_threadpool(connectors.fetch, job.workspace_id, config.source)
        return await imports.ingest(
            db,
            job.workspace_id,
            job.created_by,
            config.name,
            config.name + ".json",
            raw,
            "json",
            kind,
            commit=False,
            checkpoint=checkpoint,
        )
    return await imports.ingest(
        db,
        job.workspace_id,
        job.created_by,
        p["name"],
        p["filename"],
        job.content,
        Path(p["filename"]).suffix.lower()[1:],
        "file",
        sheet=p.get("sheet"),
        identifier=p.get("identifier"),
        commit=False,
        checkpoint=checkpoint,
    )


@celery.task(name="dataforge.import")
def execute(job_id):
    from app.services.jobs import execute_job

    run_async(execute_job(job_id))
