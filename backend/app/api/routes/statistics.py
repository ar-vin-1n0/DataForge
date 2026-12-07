from uuid import UUID

from fastapi import APIRouter, Depends
from sqlmodel import select

from app.api.dependencies import DB, workspace_access
from app.core.permissions import Permission
from app.models import UsageStatistic

router = APIRouter(prefix="/workspaces/{workspace_id}/statistics", tags=["monitoring"])


@router.get("", status_code=200, response_model=dict[str, int])
async def metrics(
    workspace_id: UUID,
    db: DB,
    current=Depends(workspace_access(Permission.WORKSPACE_UPDATE, lock_for_write=True)),
):
    return dict(
        (
            await db.execute(
                select(UsageStatistic.metric, UsageStatistic.count).where(
                    UsageStatistic.workspace_id == workspace_id
                )
            )
        ).all()
    )
