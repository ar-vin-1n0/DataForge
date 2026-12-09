from uuid import UUID

from fastapi import HTTPException
from sqlmodel import select
from starlette.concurrency import run_in_threadpool

from app.core.permissions import Permission, has_workspace_permission
from app.models import PipelineRun
from app.schemas.pipeline import Definition
from app.services import connectors, datasets, imports, publication, quality_reports
from app.services.dependencies import execution_order
from app.services.notifications import alerts
from app.services.notifications.in_app import notify
from app.services.transformations.engine import transform


async def perform(db, job, checkpoint):
    graph = Definition.model_validate(job.payload["definition"])
    nodes = {n.key: n for n in graph.steps}
    run = await db.scalar(select(PipelineRun).where(PipelineRun.job_id == job.id))
    outputs = {}
    for i, key in enumerate(execution_order(graph.steps), 1):
        node = nodes[key]
        op = node.operation
        source = getattr(op, "source", None)
        parents = node.requires + ([source] if source else [])
        if any(outputs[k]["status"] != "ok" for k in parents):
            outputs[key] = {"status": "skipped"}
            continue
        await checkpoint(35 + int(55 * (i - 1) / len(nodes)), f"Starting step {key}")
        affected = getattr(op, "dataset_id", None) or (
            outputs[source].get("dataset_id") if source else None
        )
        if affected:
            await checkpoint(
                35 + int(55 * (i - 1) / len(nodes)), f"Input dataset for {key}: {affected}"
            )
        permission = {
            "dataset": Permission.DATASET_READ,
            "connector": Permission.DATASET_CREATE,
        }.get(op.kind, Permission.DATASET_UPDATE)
        if not await has_workspace_permission(
            db, job.created_by, job.workspace_id, permission, lock_for_write=True
        ):
            raise HTTPException(403, "Pipeline step permission required")
        result = {"status": "ok"}
        if op.kind == "dataset":
            dataset = (await datasets.get(db, job.workspace_id, op.dataset_id, write=True)).id
        elif op.kind == "connector":
            config = await connectors.get(db, job.workspace_id, op.connector_id)
            raw, kind = await run_in_threadpool(connectors.fetch, job.workspace_id, config.source)
            upload = await imports.ingest(
                db,
                job.workspace_id,
                job.created_by,
                config.name,
                config.name + ".json",
                raw,
                "json",
                kind,
                commit=False,
            )
            dataset = upload.dataset_id
        else:
            dataset = UUID(outputs[source]["dataset_id"])
            if op.kind == "validate":
                report = await quality_reports.run(db, dataset, commit=False)
                result["report_id"] = str(report.id)
                if report.invalid and op.stop_on_invalid:
                    result["status"] = "blocked"
                    await notify(
                        db,
                        job.workspace_id,
                        await alerts.admins(db, job.workspace_id),
                        "pipeline.blocked",
                        "Validation blocked dependent pipeline steps.",
                        run.id,
                    )
            elif op.kind == "transform":
                changed = await transform(db, job.workspace_id, dataset, op.pipeline, commit=False)
                dataset = changed.output_dataset_id
            else:
                review = await publication.submit(db, dataset, job.created_by, commit=False)
                result["review_id"] = str(review.id)
        result["dataset_id"] = str(dataset)
        outputs[key] = result
        await checkpoint(35 + int(55 * i / len(nodes)), f"{key}: {result['status']}")
    run.outputs = outputs
    await db.flush()
    return run
