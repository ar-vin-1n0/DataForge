from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from app.api.dependencies import DB, Principal, workspace_access
from app.core.permissions import Permission
from app.models import Workspace
from app.schemas.workspace import GrantMember, MemberResponse, WorkspaceResponse
from app.services.memberships import grant_workspace_membership

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


@router.get("/{workspace_id}", response_model=WorkspaceResponse)
async def view_workspace(
    workspace_id: UUID,
    db: DB,
    current: Annotated[Principal, Depends(workspace_access(Permission.WORKSPACE_VIEW))],
):
    return await db.get(Workspace, workspace_id)


@router.post("/{workspace_id}/members", response_model=MemberResponse, status_code=201)
async def grant_member(
    workspace_id: UUID,
    data: GrantMember,
    db: DB,
    current: Annotated[Principal, Depends(workspace_access(Permission.MEMBER_MANAGE))],
):
    try:
        member = await grant_workspace_membership(
            db, current.user.id, workspace_id, data.user_id, data.role
        )
    except PermissionError as exc:
        raise HTTPException(403, "Workspace permission required") from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    await db.commit()
    return member
