import asyncio

from celery import Celery

from app.core.config import settings
from app.database.connection import engine

celery = Celery(
    "dataforge",
    broker=settings.celery_broker_url,
    include=[
        "app.tasks.imports",
        "app.tasks.pipelines",
        "app.tasks.validation",
        "app.tasks.transformations",
        "app.services.job_recovery",
        "app.services.webhooks",
    ],
)
celery.conf.update(
    task_ignore_result=True,
    accept_content=["json"],
    task_serializer="json",
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_time_limit=600,
    broker_transport_options={"visibility_timeout": 900},
    beat_schedule={
        "due-pipelines": {"task": "dataforge.schedule", "schedule": 30.0},
        "webhook-deliveries": {"task": "dataforge.webhooks", "schedule": 15.0},
        "recover-unfinished": {"task": "dataforge.recover", "schedule": 60.0},
    },
)


def run_async(coro):
    async def run():
        try:
            return await coro
        finally:
            await engine.dispose()

    return asyncio.run(run())
