from fastapi import HTTPException
from sqlalchemy import delete
from sqlmodel import select

from app.models import (
    Job,
    Pipeline,
    PipelineDependency,
    PipelineRun,
    PipelineStep,
    Schedule,
)
from app.schemas.pipeline import Definition
from app.services import analytics, audit, connectors, datasets


async def get(db, wid, pid, lock=False):
    stmt = select(Pipeline).where(Pipeline.workspace_id == wid, Pipeline.id == pid)
    item = await db.scalar(stmt.with_for_update() if lock else stmt)
    if item is None:
        raise HTTPException(404, "Pipeline not found")
    return item


async def definition(db, item):
    nodes = list(
        await db.scalars(
            select(PipelineStep)
            .where(PipelineStep.pipeline_id == item.id)
            .order_by(PipelineStep.key)
        )
    )
    deps = {n.key: [] for n in nodes}
    for edge in await db.scalars(
        select(PipelineDependency)
        .where(PipelineDependency.pipeline_id == item.id)
        .order_by(PipelineDependency.requires)
    ):
        deps[edge.step].append(edge.requires)
    return Definition(
        name=item.name,
        max_attempts=item.max_attempts,
        steps=[
            {
                "key": n.key,
                "requires": deps[n.key],
                "operation": n.operation,
                "position": n.position,
            }
            for n in nodes
        ],
    )


async def save(db, wid, actor, data, item=None):
    creating = item is None
    if creating:
        item = Pipeline(workspace_id=wid, name=data.name)
        db.add(item)
        await db.flush()
    else:
        await db.execute(delete(PipelineStep).where(PipelineStep.pipeline_id == item.id))
        # A changed graph needs its scheduling actor to authorize it again.
        await db.execute(delete(Schedule).where(Schedule.pipeline_id == item.id))
    item.name, item.max_attempts = data.name, data.max_attempts
    for step in data.steps:
        op = step.operation
        if op.kind == "dataset":
            await datasets.get(db, wid, op.dataset_id)
        if op.kind == "connector":
            await connectors.get(db, wid, op.connector_id)
        if op.kind == "transform":
            for operation in op.pipeline.steps:
                if operation.op in ("merge", "join"):
                    await datasets.get(db, wid, operation.other_dataset_id)
        db.add(
            PipelineStep(
                pipeline_id=item.id,
                key=step.key,
                position=step.position.model_dump() if step.position else None,
                operation=op.model_dump(mode="json"),
            )
        )
    await db.flush()
    for step in data.steps:
        db.add_all(
            PipelineDependency(pipeline_id=item.id, step=step.key, requires=k)
            for k in step.requires
        )
    audit.record(db, wid, actor, "pipeline.created" if creating else "pipeline.updated", item.id)
    await db.commit()
    return item


async def queue(db, item, actor, trigger):
    from app.services.jobs import log

    graph = await definition(db, item)
    job = Job(
        workspace_id=item.workspace_id,
        created_by=actor,
        kind="pipeline",
        payload={"definition": graph.model_dump(mode="json")},
    )
    db.add(job)
    await db.flush()
    log(db, job, "Queued pipeline")
    run = PipelineRun(pipeline_id=item.id, trigger=trigger, job_id=job.id)
    db.add(run)
    await db.flush()
    audit.record(db, item.workspace_id, actor, "pipeline." + trigger, run.id)
    await analytics.increment(db, item.workspace_id, "pipeline.runs")
    return run


def run_info(run, job):
    return {
        "id": run.id,
        "job_id": job.id,
        "status": "blocked"
        if job.status == "succeeded"
        and any(step["status"] == "blocked" for step in run.outputs.values())
        else job.status,
        "attempt": job.attempt,
        "created_at": run.created_at,
        "trigger": run.trigger,
        "outputs": run.outputs,
    }
