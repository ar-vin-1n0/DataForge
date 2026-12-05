from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.dependencies import DB, Current, Page, Principal, workspace_access
from app.core.permissions import Permission
from app.schemas.workspace import (
    GrantMember,
    MemberResponse,
    RecoverAdmin,
    WorkspaceCreate,
    WorkspaceResponse,
    WorkspaceRoleUpdate,
    WorkspaceUpdate,
)
from app.services import memberships, workspaces

router = APIRouter(tags=["workspaces"])
Viewer = Annotated[Principal, Depends(workspace_access(Permission.WORKSPACE_VIEW))]
Manager = Annotated[Principal, Depends(workspace_access(Permission.MEMBER_MANAGE))]


@router.post(
    "/organizations/{organization_id}/workspaces", response_model=WorkspaceResponse, status_code=201
)
async def create(organization_id: UUID, data: WorkspaceCreate, current: Current, db: DB):
    result = await workspaces.create_workspace(
        db, current.user.id, organization_id, **data.model_dump()
    )
    await db.commit()
    return result


@router.get("/organizations/{organization_id}/workspaces", response_model=list[WorkspaceResponse])
async def organization_workspaces(
    organization_id: UUID, current: Current, db: DB, page: Page, archived: bool | None = None
):
    return await workspaces.list_workspaces(
        db, current.user.id, page.limit, page.offset, organization_id, archived
    )


@router.get("/workspaces", response_model=list[WorkspaceResponse])
async def list_workspaces(current: Current, db: DB, page: Page, archived: bool | None = None):
    return await workspaces.list_workspaces(
        db, current.user.id, page.limit, page.offset, None, archived
    )


@router.get("/workspaces/{workspace_id}", response_model=WorkspaceResponse)
async def view(workspace_id: UUID, current: Viewer, db: DB):
    return await workspaces.get_workspace(db, current.user.id, workspace_id)


@router.patch("/workspaces/{workspace_id}", response_model=WorkspaceResponse)
async def update(workspace_id: UUID, data: WorkspaceUpdate, current: Manager, db: DB):
    result = await workspaces.update_workspace(
        db, current.user.id, workspace_id, data.model_dump(exclude_unset=True)
    )
    await db.commit()
    return result


@router.post("/workspaces/{workspace_id}/archive", status_code=204)
async def archive(workspace_id: UUID, current: Current, db: DB):
    await workspaces.set_workspace_archived(db, current.user.id, workspace_id, True)
    await db.commit()


@router.post("/workspaces/{workspace_id}/restore", status_code=204)
async def restore(workspace_id: UUID, current: Current, db: DB):
    await workspaces.set_workspace_archived(db, current.user.id, workspace_id, False)
    await db.commit()


@router.post("/workspaces/{workspace_id}/recover-admin", status_code=204)
async def recover_admin(workspace_id: UUID, data: RecoverAdmin, current: Current, db: DB):
    await workspaces.recover_workspace_admin(db, current.user.id, workspace_id, data.user_id)
    await db.commit()


@router.get("/workspaces/{workspace_id}/members", response_model=list[MemberResponse])
async def members(workspace_id: UUID, current: Viewer, db: DB, page: Page):
    return await workspaces.list_workspace_members(
        db, current.user.id, workspace_id, page.limit, page.offset
    )


@router.post("/workspaces/{workspace_id}/members", response_model=MemberResponse, status_code=201)
async def grant_member(workspace_id: UUID, data: GrantMember, current: Manager, db: DB):
    result = await memberships.grant_workspace_membership(
        db, current.user.id, workspace_id, data.user_id, data.role
    )
    await db.commit()
    return result


@router.patch("/workspaces/{workspace_id}/members/{user_id}", status_code=204)
async def change_role(
    workspace_id: UUID, user_id: UUID, data: WorkspaceRoleUpdate, current: Manager, db: DB
):
    await memberships.change_workspace_membership(
        db, current.user.id, workspace_id, user_id, data.role
    )
    await db.commit()


@router.delete("/workspaces/{workspace_id}/members/{user_id}", status_code=204)
async def remove_member(workspace_id: UUID, user_id: UUID, current: Manager, db: DB):
    await memberships.change_workspace_membership(db, current.user.id, workspace_id, user_id, None)
    await db.commit()
