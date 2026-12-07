from datetime import UTC, datetime, timedelta

from sqlmodel import select

from app.core.permissions import Permission, has_workspace_permission
from app.database.connection import AsyncSessionLocal
from app.models import Pipeline, Schedule
from app.services import audit, jobs, pipelines


def next_due(now, weekday, hour, minute):
    candidate = (now + timedelta(days=(weekday - now.weekday()) % 7)).replace(
        hour=hour, minute=minute, second=0, microsecond=0
    )
    return candidate if candidate > now else candidate + timedelta(days=7)


async def tick_one(db, now):
    item = await db.scalar(
        select(Pipeline)
        .join(Schedule)
        .where(Schedule.due_at <= now)
        .order_by(Schedule.due_at)
        .limit(1)
        .with_for_update(of=Pipeline, skip_locked=True)
    )
    if item is None:
        return None
    schedule = await db.scalar(
        select(Schedule).where(Schedule.pipeline_id == item.id).with_for_update()
    )
    if not schedule or schedule.due_at > now:
        return None
    if not await has_workspace_permission(
        db, schedule.actor_id, item.workspace_id, Permission.PIPELINE_EXECUTE
    ):
        audit.record(db, item.workspace_id, schedule.actor_id, "schedule.disabled", item.id)
        await db.delete(schedule)
        return False
    run = await pipelines.queue(db, item, schedule.actor_id, "scheduled")
    schedule.due_at = next_due(now, schedule.weekday, schedule.hour, schedule.minute)
    return run.job_id


async def enqueue_due():
    for _ in range(100):
        async with AsyncSessionLocal.begin() as db:
            jid = await tick_one(db, datetime.now(UTC))
        if jid is None:
            break
        if jid:
            await jobs.dispatch(jid, "pipeline")
