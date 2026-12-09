from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import defer
from sqlmodel import select

from app.api.dependencies import DB, Page, workspace_access
from app.core.permissions import Permission
from app.models.snapshot import DatasetSnapshot
from app.models.validation_error import QualityReport, ValidationError
from app.models.validation_rule import ValidationRule
from app.schemas.validation import (
    InvalidRecord,
    IssueFacet,
    ReportResponse,
    Rule,
    RuleResponse,
    SnapshotResponse,
    SnapshotSummary,
)
from app.services import datasets, publication, quality_reports

router = APIRouter(
    prefix="/workspaces/{workspace_id}/datasets/{dataset_id}", tags=["data quality and publishing"]
)


@router.post("/validation/rules", response_model=RuleResponse, status_code=201)
async def create_rule(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    definition: Rule,
    current=Depends(workspace_access(Permission.DATASET_UPDATE, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=True)
    if definition.column not in {c.name for c in await datasets.columns(db, dataset_id)}:
        raise HTTPException(422, "Unknown rule column")
    item = ValidationRule(dataset_id=dataset_id, definition=definition.model_dump(mode="json"))
    db.add(item)
    await db.commit()
    return item


@router.get("/validation/rules", response_model=list[RuleResponse], status_code=200)
async def list_rules(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    page: Page,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=False)
    return (
        await db.scalars(
            select(ValidationRule)
            .where(ValidationRule.dataset_id == dataset_id)
            .order_by(ValidationRule.id)
            .limit(page.limit)
            .offset(page.offset)
        )
    ).all()


@router.delete("/validation/rules/{rule_id}", status_code=204)
async def delete_rule(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    rule_id: UUID,
    current=Depends(workspace_access(Permission.DATASET_UPDATE, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=True)
    rule = await db.scalar(
        select(ValidationRule).where(
            ValidationRule.id == rule_id, ValidationRule.dataset_id == dataset_id
        )
    )
    if rule is None:
        raise HTTPException(404, "Rule not found")
    await db.delete(rule)
    await db.commit()


@router.post("/validation/reports", response_model=ReportResponse, status_code=201)
async def validate(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_UPDATE, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=True)
    return await quality_reports.run(db, dataset_id)


@router.get("/validation/reports", response_model=list[ReportResponse], status_code=200)
async def reports(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    page: Page,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=False)
    return (
        await db.scalars(
            select(QualityReport)
            .where(QualityReport.dataset_id == dataset_id)
            .order_by(QualityReport.created_at.desc(), QualityReport.id)
            .limit(page.limit)
            .offset(page.offset)
        )
    ).all()


@router.get("/validation/reports/{report_id}", response_model=ReportResponse, status_code=200)
async def get_report(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    report_id: UUID,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=False)
    return await quality_reports.get_report(db, dataset_id, report_id)


@router.get("/validation/reports/{report_id}/facets", response_model=list[IssueFacet])
async def issue_facets(
    workspace_id: UUID,
    dataset_id: UUID,
    report_id: UUID,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_READ)),
):
    await datasets.get(db, workspace_id, dataset_id)
    await quality_reports.get_report(db, dataset_id, report_id)
    return (
        (
            await db.execute(
                text("""
        SELECT issue->>'code' AS code, issue->>'column' AS column,
               issue->>'rule_id' AS rule_id, count(DISTINCT record_id) AS rows
        FROM validation_errors CROSS JOIN LATERAL jsonb_array_elements(issues) AS issue
        WHERE report_id = :report GROUP BY 1, 2, 3 ORDER BY 1, 2, 3
    """),
                {"report": report_id},
            )
        )
        .mappings()
        .all()
    )


@router.get(
    "/validation/reports/{report_id}/invalid-records",
    response_model=list[InvalidRecord],
    status_code=200,
)
async def invalid_records(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    report_id: UUID,
    page: Page,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=False)
    await quality_reports.get_report(db, dataset_id, report_id)
    return (
        await db.scalars(
            select(ValidationError)
            .where(ValidationError.report_id == report_id)
            .order_by(ValidationError.record_id)
            .limit(page.limit)
            .offset(page.offset)
        )
    ).all()


@router.post("/snapshots", response_model=SnapshotSummary, status_code=201)
async def publish(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_PUBLISH, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=True)
    return await publication.publish(db, dataset_id, current.user.id)


@router.get("/snapshots", response_model=list[SnapshotSummary], status_code=200)
async def snapshots(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    page: Page,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=False)
    return (
        await db.scalars(
            select(DatasetSnapshot)
            .options(defer(DatasetSnapshot.records))
            .where(DatasetSnapshot.dataset_id == dataset_id)
            .order_by(DatasetSnapshot.version.desc())
            .limit(page.limit)
            .offset(page.offset)
        )
    ).all()


@router.get("/snapshots/{version}", response_model=SnapshotResponse, status_code=200)
async def snapshot(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    version: int,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=False)
    item = await db.scalar(
        select(DatasetSnapshot).where(
            DatasetSnapshot.dataset_id == dataset_id, DatasetSnapshot.version == version
        )
    )
    if item is None:
        raise HTTPException(404, "Snapshot not found")
    return item


@router.put("/validation/rules/{rule_id}", response_model=RuleResponse)
async def replace_rule(
    workspace_id: UUID,
    dataset_id: UUID,
    rule_id: UUID,
    definition: Rule,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_UPDATE, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=True)
    rule = await db.scalar(
        select(ValidationRule).where(
            ValidationRule.dataset_id == dataset_id, ValidationRule.id == rule_id
        )
    )
    if rule is None:
        raise HTTPException(404, "Rule not found")
    if definition.column not in {c.name for c in await datasets.columns(db, dataset_id)}:
        raise HTTPException(422, "Unknown rule column")
    rule.definition = definition.model_dump(mode="json")
    await db.commit()
    return rule
