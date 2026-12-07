from sqlmodel import select

from app.database.connection import AsyncSessionLocal
from app.models import Job
from app.services.jobs import ACTIVE, dispatch, try_lock
from app.tasks.celery_app import celery, run_async


async def recover():
    async with AsyncSessionLocal() as db:
        pending = (await db.execute(select(Job.id, Job.kind).where(Job.status.in_(ACTIVE)))).all()
    for jid, kind in pending:
        async with AsyncSessionLocal.begin() as db:
            available = await try_lock(db, jid)
        if available:
            await dispatch(jid, kind)


@celery.task(name="dataforge.recover")
def recover_task():
    run_async(recover())
