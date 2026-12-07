from sqlmodel import select

from app.models import Dataset, WorkspaceMember
from app.models.enums import WorkspaceRole
from app.services import analytics, audit

from .in_app import notify


async def admins(db, wid):
    return list(
        await db.scalars(
            select(WorkspaceMember.user_id).where(
                WorkspaceMember.workspace_id == wid, WorkspaceMember.role == WorkspaceRole.ADMIN
            )
        )
    )


async def quality(db, report):
    wid = await db.scalar(select(Dataset.workspace_id).where(Dataset.id == report.dataset_id))
    await analytics.increment(db, wid, "quality.reports")
    if report.invalid:
        await notify(
            db,
            wid,
            await admins(db, wid),
            "quality.invalid",
            f"{report.invalid} of {report.total} records need review.",
            report.id,
        )
        await analytics.increment(db, wid, "quality.invalid_records", report.invalid)


async def terminal(db, job):
    kind = f"job.{job.status}"
    recipients = [job.created_by]
    if job.kind == "pipeline" and job.status == "failed":
        kind = "pipeline.failed"
        recipients.extend(await admins(db, job.workspace_id))
    await notify(
        db,
        job.workspace_id,
        recipients,
        kind,
        f"{job.kind.capitalize()} job {job.status} after {job.attempt} attempt(s).",
        job.id,
    )
    audit.record(db, job.workspace_id, job.created_by, kind, job.id)
    await analytics.increment(db, job.workspace_id, kind)
