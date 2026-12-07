from uuid import UUID

from app.schemas.transformation import TransformRequest
from app.services.transformations.engine import transform
from app.tasks.celery_app import celery, run_async


async def perform(db, job, checkpoint):
    return await transform(
        db,
        job.workspace_id,
        UUID(job.payload["dataset_id"]),
        TransformRequest.model_validate(job.payload["pipeline"]),
        commit=False,
        checkpoint=checkpoint,
    )


@celery.task(name="dataforge.transform")
def execute(job_id):
    from app.services.jobs import execute_job

    run_async(execute_job(job_id))
