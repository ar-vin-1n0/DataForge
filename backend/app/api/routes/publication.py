from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import update
from sqlalchemy.orm import defer
from sqlmodel import select

from app.api.dependencies import DB, Page, workspace_access
from app.core.permissions import Permission
from app.models import Approval, Webhook, WebhookDelivery
from app.schemas.publication import (
    Decision,
    DeliveryInfo,
    HookInfo,
    ReviewDetail,
    ReviewInfo,
    Subscription,
)
from app.services import datasets, publication, webhooks

router = APIRouter(prefix="/workspaces/{workspace_id}/datasets/{dataset_id}", tags=["publishing"])


@router.post("/reviews", response_model=ReviewInfo, status_code=201)
async def submit_review(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_UPDATE, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=True)
    return await publication.submit(db, dataset_id, current.user.id)


@router.get("/reviews", response_model=list[ReviewInfo], status_code=200)
async def reviews(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    page: Page,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=False)
    return (
        await db.scalars(
            select(Approval)
            .options(defer(Approval.columns), defer(Approval.records))
            .where(Approval.dataset_id == dataset_id)
            .order_by(Approval.created_at.desc(), Approval.id)
            .limit(page.limit)
            .offset(page.offset)
        )
    ).all()


@router.get("/reviews/{review_id}", response_model=ReviewDetail, status_code=200)
async def get_review(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    review_id: UUID,
    current=Depends(workspace_access(Permission.DATASET_READ, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=False)
    return await publication.get_review(db, dataset_id, review_id)


@router.post("/reviews/{review_id}/decision", response_model=ReviewInfo, status_code=200)
async def review_decision(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    review_id: UUID,
    data: Decision,
    current=Depends(workspace_access(Permission.DATASET_PUBLISH, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=True)
    return await publication.decide(db, dataset_id, review_id, current.user.id, data)


@router.post("/webhooks", response_model=HookInfo, status_code=201)
async def subscribe(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    data: Subscription,
    current=Depends(workspace_access(Permission.DATASET_PUBLISH, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=True)
    webhooks.destination(workspace_id, data.destination)
    hook = await db.scalar(
        select(Webhook).where(
            Webhook.dataset_id == dataset_id, Webhook.destination == data.destination
        )
    )
    if hook is None:
        hook = Webhook(dataset_id=dataset_id, destination=data.destination)
        db.add(hook)
    hook.enabled = True
    await db.commit()
    return hook


@router.get("/webhooks", response_model=list[HookInfo], status_code=200)
async def subscriptions(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    page: Page,
    current=Depends(workspace_access(Permission.DATASET_PUBLISH, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=False)
    return (
        await db.scalars(
            select(Webhook)
            .where(Webhook.dataset_id == dataset_id)
            .order_by(Webhook.id)
            .limit(page.limit)
            .offset(page.offset)
        )
    ).all()


@router.delete("/webhooks/{hook_id}", status_code=204)
async def unsubscribe(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    hook_id: UUID,
    current=Depends(workspace_access(Permission.DATASET_PUBLISH, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=True)
    hook = await db.scalar(
        select(Webhook).where(Webhook.dataset_id == dataset_id, Webhook.id == hook_id)
    )
    if hook is None:
        raise HTTPException(404, "Webhook not found")
    hook.enabled = False
    await db.execute(
        update(WebhookDelivery)
        .where(WebhookDelivery.webhook_id == hook_id, WebhookDelivery.status == "pending")
        .values(status="skipped")
    )
    await db.commit()


@router.get("/webhook-deliveries", response_model=list[DeliveryInfo], status_code=200)
async def deliveries(
    workspace_id: UUID,
    dataset_id: UUID,
    db: DB,
    page: Page,
    current=Depends(workspace_access(Permission.DATASET_PUBLISH, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=False)
    return (
        await db.scalars(
            select(WebhookDelivery)
            .join(Webhook)
            .where(Webhook.dataset_id == dataset_id)
            .order_by(WebhookDelivery.next_attempt.desc(), WebhookDelivery.id)
            .limit(page.limit)
            .offset(page.offset)
        )
    ).all()


@router.post("/webhook-deliveries/{delivery_id}/retry", response_model=DeliveryInfo)
async def retry_delivery(
    workspace_id: UUID,
    dataset_id: UUID,
    delivery_id: UUID,
    db: DB,
    current=Depends(workspace_access(Permission.DATASET_PUBLISH, lock_for_write=True)),
):
    await datasets.get(db, workspace_id, dataset_id, write=True)
    item = await db.scalar(
        select(WebhookDelivery)
        .join(Webhook)
        .where(Webhook.dataset_id == dataset_id, Webhook.enabled, WebhookDelivery.id == delivery_id)
        .with_for_update()
    )
    if item is None:
        raise HTTPException(404, "Active webhook delivery not found")
    if item.status != "failed":
        raise HTTPException(409, "Only failed deliveries can be retried")
    item.status = "pending"
    item.next_attempt = datetime.now(UTC)
    await db.commit()
    return item
