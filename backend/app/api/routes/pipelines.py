from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete
from sqlmodel import select

from app.api.dependencies import DB, Page, workspace_access
from app.core.permissions import Permission
from app.models import (
    Job,
    JobLog,
    Pipeline,
    PipelineRun,
    Schedule,
)
from app.schemas.pipeline import (
    Definition,
    PipelineDetail,
    PipelineInfo,
    RunInfo,
    RunDetail,
    ScheduleInfo,
    Weekly,
)
from app.services import audit, jobs, pipelines, scheduler

router = APIRouter(prefix="/workspaces/{workspace_id}/pipelines", tags=["pipelines"])


@router.post("", status_code=201, response_model=PipelineInfo)
async def create(
    workspace_id: UUID,
    db: DB,
    data: Definition,
    current=Depends(workspace_access(Permission.PIPELINE_CREATE, lock_for_write=True)),
):
    return await pipelines.save(db, workspace_id, current.user.id, data)


@router.get("", status_code=200, response_model=list[PipelineInfo])
async def list_pipelines(
    workspace_id: UUID,
    db: DB,
    page: Page,
    current=Depends(workspace_access(Permission.WORKSPACE_VIEW, lock_for_write=True)),
):
    return (
        await db.scalars(
            select(Pipeline)
            .where(Pipeline.workspace_id == workspace_id)
            .order_by(Pipeline.name, Pipeline.id)
            .limit(page.limit)
            .offset(page.offset)
        )
    ).all()


@router.get("/{pipeline_id}", status_code=200, response_model=PipelineDetail)
async def detail(
    workspace_id: UUID,
    db: DB,
    pipeline_id: UUID,
    current=Depends(workspace_access(Permission.WORKSPACE_VIEW, lock_for_write=True)),
):
    item = await pipelines.get(db, workspace_id, pipeline_id, True)
    graph = await pipelines.definition(db, item)
    return {"id": item.id, **graph.model_dump()}


@router.put("/{pipeline_id}", status_code=200, response_model=PipelineInfo)
async def update(
    workspace_id: UUID,
    db: DB,
    pipeline_id: UUID,
    data: Definition,
    current=Depends(workspace_access(Permission.PIPELINE_CREATE, lock_for_write=True)),
):
    item = await pipelines.get(db, workspace_id, pipeline_id, True)
    return await pipelines.save(db, workspace_id, current.user.id, data, item)


@router.delete("/{pipeline_id}", status_code=204)
async def remove(
    workspace_id: UUID,
    db: DB,
    pipeline_id: UUID,
    current=Depends(workspace_access(Permission.PIPELINE_CREATE, lock_for_write=True)),
):
    item = await pipelines.get(db, workspace_id, pipeline_id, True)
    active = await db.scalar(
        select(PipelineRun.id)
        .join(Job)
        .where(PipelineRun.pipeline_id == pipeline_id, Job.status.in_(jobs.ACTIVE))
        .limit(1)
    )
    if active:
        raise HTTPException(409, "Finish or cancel active runs first")
    audit.record(db, workspace_id, current.user.id, "pipeline.deleted", pipeline_id)
    await db.delete(item)
    await db.commit()


@router.post("/{pipeline_id}/runs", status_code=202, response_model=RunInfo)
async def execute(
    workspace_id: UUID,
    db: DB,
    pipeline_id: UUID,
    current=Depends(workspace_access(Permission.PIPELINE_EXECUTE, lock_for_write=True)),
):
    item = await pipelines.get(db, workspace_id, pipeline_id, True)
    run = await pipelines.queue(db, item, current.user.id, "manual")
    job = await db.get(Job, run.job_id)
    await db.commit()
    await jobs.dispatch(job.id, "pipeline")
    return pipelines.run_info(run, job)


@router.get("/{pipeline_id}/runs", status_code=200, response_model=list[RunInfo])
async def runs(
    workspace_id: UUID,
    db: DB,
    pipeline_id: UUID,
    page: Page,
    current=Depends(workspace_access(Permission.WORKSPACE_VIEW, lock_for_write=True)),
):
    await pipelines.get(db, workspace_id, pipeline_id)
    rows = await db.execute(
        select(PipelineRun, Job)
        .join(Job)
        .where(PipelineRun.pipeline_id == pipeline_id)
        .order_by(PipelineRun.created_at.desc())
        .limit(page.limit)
        .offset(page.offset)
    )
    return [pipelines.run_info(run, job) for run, job in rows]


@router.get("/runs/{reference}", response_model=RunDetail)
async def inspect_run(
    workspace_id: UUID,
    reference: UUID,
    db: DB,
    current=Depends(workspace_access(Permission.WORKSPACE_VIEW)),
):
    result = (
        await db.execute(
            select(PipelineRun, Job)
            .join(Job)
            .where(
                Job.workspace_id == workspace_id,
                (PipelineRun.id == reference) | (Job.id == reference),
            )
        )
    ).one_or_none()
    if not result:
        raise HTTPException(404, "Pipeline run not found")
    run, job = result
    events = (
        await db.scalars(
            select(JobLog)
            .where(JobLog.job_id == job.id, JobLog.attempt == job.attempt)
            .order_by(JobLog.created_at.desc(), JobLog.id.desc())
        )
    ).all()
    step = next((key for key, output in run.outputs.items() if output["status"] == "blocked"), None)
    if job.status == "failed":
        step = next(
            (
                e.message.removeprefix("Starting step ")
                for e in events
                if e.message.startswith("Starting step ")
            ),
            None,
        )
    prefix = f"Input dataset for {step}: "
    affected = run.outputs.get(step, {}).get("dataset_id") or next(
        (
            event.message.removeprefix(prefix)
            for event in events
            if event.message.startswith(prefix)
        ),
        None,
    )
    error = next((e.message for e in events if e.message.startswith("Failed (")), None)
    return {
        **pipelines.run_info(run, job),
        "pipeline_id": run.pipeline_id,
        "definition": job.payload["definition"],
        "attention_step": step,
        "affected_dataset_id": affected,
        "error": error,
    }


@router.put("/{pipeline_id}/schedule", status_code=200, response_model=ScheduleInfo)
async def schedule(
    workspace_id: UUID,
    db: DB,
    pipeline_id: UUID,
    data: Weekly,
    current=Depends(workspace_access(Permission.PIPELINE_CREATE, lock_for_write=True)),
):
    item = await pipelines.get(db, workspace_id, pipeline_id, True)
    rule = await db.scalar(select(Schedule).where(Schedule.pipeline_id == item.id))
    if rule is None:
        rule = Schedule(pipeline_id=item.id)
        db.add(rule)
    rule.weekday, rule.hour, rule.minute = data.weekday, data.hour, data.minute
    rule.actor_id = current.user.id
    rule.due_at = scheduler.next_due(datetime.now(UTC), data.weekday, data.hour, data.minute)
    audit.record(db, workspace_id, current.user.id, "schedule.updated", item.id)
    await db.commit()
    return rule


@router.get("/{pipeline_id}/schedule", status_code=200, response_model=ScheduleInfo | None)
async def get_schedule(
    workspace_id: UUID,
    db: DB,
    pipeline_id: UUID,
    current=Depends(workspace_access(Permission.WORKSPACE_VIEW, lock_for_write=True)),
):
    await pipelines.get(db, workspace_id, pipeline_id)
    return await db.scalar(select(Schedule).where(Schedule.pipeline_id == pipeline_id))


@router.delete("/{pipeline_id}/schedule", status_code=204)
async def unschedule(
    workspace_id: UUID,
    db: DB,
    pipeline_id: UUID,
    current=Depends(workspace_access(Permission.PIPELINE_CREATE, lock_for_write=True)),
):
    item = await pipelines.get(db, workspace_id, pipeline_id, True)
    await db.execute(delete(Schedule).where(Schedule.pipeline_id == item.id))
    audit.record(db, workspace_id, current.user.id, "schedule.removed", item.id)
    await db.commit()
