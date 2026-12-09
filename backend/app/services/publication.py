from fastapi import HTTPException
from sqlalchemy import func
from sqlmodel import select

from app.models import (
    Approval,
    Dataset,
    DatasetSnapshot,
    OutboxEvent,
    Webhook,
    WebhookDelivery,
)
from app.services import analytics, audit
from app.services.transformations.cleaning import identity
from app.services.transformations.engine import read_table


async def draft(db, dataset_id):
    schema, rows = await read_table(db, dataset_id)
    return schema, [{"id": str(row.id), "data": row.data} for row in rows]


async def capture(db, dataset_id, actor, schema, records):
    """The caller holds the dataset lock through commit."""
    last = await db.scalar(
        select(func.max(DatasetSnapshot.version)).where(DatasetSnapshot.dataset_id == dataset_id)
    )
    snapshot = DatasetSnapshot(
        dataset_id=dataset_id,
        version=(last or 0) + 1,
        created_by=actor,
        columns=schema,
        records=records,
    )
    db.add(snapshot)
    await db.flush()
    event = OutboxEvent(
        version_id=snapshot.id,
        payload={
            "type": "dataset.published",
            "dataset_id": str(dataset_id),
            "version": snapshot.version,
        },
    )
    db.add(event)
    await db.flush()
    hooks = await db.scalars(
        select(Webhook.id).where(Webhook.dataset_id == dataset_id, Webhook.enabled)
    )
    db.add_all(WebhookDelivery(webhook_id=hook, event_id=event.id) for hook in hooks)
    workspace_id = await db.scalar(select(Dataset.workspace_id).where(Dataset.id == dataset_id))
    audit.record(db, workspace_id, actor, "dataset.published", snapshot.id)
    await analytics.increment(db, workspace_id, "versions.published")
    return snapshot


async def publish(db, dataset_id, user_id):
    if await db.scalar(select(Approval.id).where(Approval.dataset_id == dataset_id).limit(1)):
        raise HTTPException(409, "Submit this dataset for review before publishing")
    snapshot = await capture(db, dataset_id, user_id, *await draft(db, dataset_id))
    await db.commit()
    return snapshot


async def submit(db, dataset_id, actor, *, commit=True):
    pending = await db.scalar(
        select(Approval).where(Approval.dataset_id == dataset_id, Approval.status == "pending")
    )
    if pending:
        pending.status = "superseded"
    schema, rows = await draft(db, dataset_id)
    review = Approval(dataset_id=dataset_id, requested_by=actor, columns=schema, records=rows)
    db.add(review)
    await db.flush()
    from app.services.notifications import alerts
    from app.services.notifications.in_app import notify

    workspace_id = await db.scalar(select(Dataset.workspace_id).where(Dataset.id == dataset_id))
    await notify(
        db,
        workspace_id,
        [u for u in await alerts.admins(db, workspace_id) if u != actor],
        "review.pending",
        "A dataset is ready for review.",
        review.id,
    )
    if commit:
        await db.commit()
    return review


async def get_review(db, dataset_id, review_id):
    review = await db.scalar(
        select(Approval).where(Approval.id == review_id, Approval.dataset_id == dataset_id)
    )
    if review is None:
        raise HTTPException(404, "Review not found")
    return review


async def decide(db, dataset_id, review_id, actor, decision):
    review = await get_review(db, dataset_id, review_id)
    if review.status != "pending":
        raise HTTPException(409, "Review already closed")
    if review.requested_by == actor:
        raise HTTPException(403, "A second reviewer is required")
    if decision.decision == "approve":
        schema, rows = await draft(db, dataset_id)
        if schema != review.columns or identity(rows) != identity(review.records):
            raise HTTPException(409, "Draft changed; submit a new review")
        version = await capture(db, dataset_id, actor, schema, rows)
        review.version = version.version
        review.status = "approved"
    else:
        review.status = "rejected"
    review.reviewed_by = actor
    review.comment = decision.comment
    await db.commit()
    return review
