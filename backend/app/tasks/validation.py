from uuid import UUID

from app.services import datasets, quality_reports
from app.tasks.celery_app import celery, run_async


async def perform(db, job, checkpoint):
    dataset_id = UUID(job.payload["dataset_id"])
    await datasets.get(db, job.workspace_id, dataset_id, write=True)
    return await quality_reports.run(db, dataset_id, commit=False, checkpoint=checkpoint)


@celery.task(name="dataforge.validation")
def execute(job_id):
    from app.services.jobs import execute_job

    run_async(execute_job(job_id))
