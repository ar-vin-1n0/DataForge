from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import select

from app.api.dependencies import DB, Page, workspace_access
from app.core.permissions import Permission
from app.models import Notification

router = APIRouter(prefix="/workspaces/{workspace_id}/notifications", tags=["notifications"])


@router.get("", status_code=200, response_model=list[Notification])
async def inbox(
    workspace_id: UUID,
    db: DB,
    page: Page,
    unread: bool = False,
    current=Depends(workspace_access(Permission.WORKSPACE_VIEW, lock_for_write=True)),
):
    stmt = select(Notification).where(
        Notification.workspace_id == workspace_id, Notification.user_id == current.user.id
    )
    if unread:
        stmt = stmt.where(~Notification.is_read)
    return (
        await db.scalars(
            stmt.order_by(Notification.created_at.desc(), Notification.id)
            .limit(page.limit)
            .offset(page.offset)
        )
    ).all()


@router.post("/{notification_id}/read", status_code=200, response_model=Notification)
async def mark_read(
    workspace_id: UUID,
    db: DB,
    notification_id: UUID,
    current=Depends(workspace_access(Permission.WORKSPACE_VIEW, lock_for_write=True)),
):
    item = await db.scalar(
        select(Notification).where(
            Notification.workspace_id == workspace_id,
            Notification.user_id == current.user.id,
            Notification.id == notification_id,
        )
    )
    if item is None:
        raise HTTPException(404, "Notification not found")
    item.is_read = True
    await db.commit()
    return item
