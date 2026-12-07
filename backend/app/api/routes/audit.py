from uuid import UUID

from fastapi import APIRouter, Depends
from sqlmodel import select

from app.api.dependencies import DB, Page, workspace_access
from app.core.permissions import Permission
from app.models import AuditLog

router = APIRouter(prefix="/workspaces/{workspace_id}/audit", tags=["monitoring"])


@router.get("", status_code=200, response_model=list[AuditLog])
async def history(
    workspace_id: UUID,
    db: DB,
    page: Page,
    current=Depends(workspace_access(Permission.WORKSPACE_UPDATE, lock_for_write=True)),
):
    return (
        await db.scalars(
            select(AuditLog)
            .where(AuditLog.workspace_id == workspace_id)
            .order_by(AuditLog.created_at.desc(), AuditLog.id)
            .limit(page.limit)
            .offset(page.offset)
        )
    ).all()
