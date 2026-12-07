from app.tasks.celery_app import celery, run_async


@celery.task(name="dataforge.pipeline")
def execute(job_id):
    from app.services.jobs import execute_job

    run_async(execute_job(job_id))


@celery.task(name="dataforge.schedule")
def tick():
    from app.services.scheduler import enqueue_due

    run_async(enqueue_due())
