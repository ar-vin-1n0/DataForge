from collections import Counter

from fastapi import HTTPException
from sqlmodel import select

from app.models.validation_error import QualityReport, ValidationError
from app.models.validation_rule import ValidationRule
from app.services.notifications import alerts
from app.services.transformations.engine import read_table
from app.services.validation import inspect


async def run(db, dataset_id, *, commit=True, checkpoint=None):
    schema, records = await read_table(db, dataset_id)
    rules = (
        await db.scalars(select(ValidationRule).where(ValidationRule.dataset_id == dataset_id))
    ).all()
    counts = Counter()
    report = QualityReport(dataset_id=dataset_id, total=len(records), invalid=0, counts={})
    db.add(report)
    await db.flush()
    for row, issues in inspect(schema, records, rules):
        report.invalid += 1
        counts.update(issue["code"] for issue in issues)
        db.add(ValidationError(report_id=report.id, record_id=row.id, data=row.data, issues=issues))
    if checkpoint:
        await checkpoint(80, "Validated draft records")
    report.counts = dict(counts)
    await alerts.quality(db, report)
    if commit:
        await db.commit()
    else:
        await db.flush()
    return report


async def get_report(db, dataset_id, report_id):
    report = await db.scalar(
        select(QualityReport).where(
            QualityReport.id == report_id, QualityReport.dataset_id == dataset_id
        )
    )
    if report is None:
        raise HTTPException(404, "Report not found")
    return report
