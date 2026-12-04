from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import OrganizationPermission, Permission
from app.models import OrganizationMember, Workspace, WorkspaceMember
from app.models.enums import WorkspaceRole
from app.services.memberships import active_workspace_admin
from app.services.tenant_access import (
    lock_organization,
    lock_users,
    lock_workspace,
    require_org,
    require_workspace,
)


async def create_workspace(
    session: AsyncSession,
    actor_id: UUID,
    organization_id: UUID,
    name: str,
    slug: str,
    description: str | None = None,
) -> Workspace:
    await lock_users(session, actor_id)
    await lock_organization(session, organization_id)
    await require_org(session, actor_id, organization_id, OrganizationPermission.CREATE_WORKSPACE)
    workspace = Workspace(
        organization_id=organization_id,
        created_by=actor_id,
        name=name,
        slug=slug,
        description=description,
    )
    session.add(WorkspaceMember(workspace=workspace, user_id=actor_id, role=WorkspaceRole.ADMIN))
    await session.flush()
    return workspace


async def set_workspace_archived(
    session: AsyncSession, actor_id: UUID, workspace_id: UUID, archived: bool
):
    await lock_users(session, actor_id)
    workspace = await lock_workspace(session, workspace_id)
    permission = Permission.WORKSPACE_ARCHIVE if archived else Permission.WORKSPACE_RESTORE
    await require_workspace(session, actor_id, workspace_id, permission)
    workspace.is_archived = archived
    await session.flush()


async def recover_workspace_admin(
    session: AsyncSession, actor_id: UUID, workspace_id: UUID, user_id: UUID
):
    users = await lock_users(session, actor_id, user_id)
    workspace = await lock_workspace(session, workspace_id)
    org_id = workspace.organization_id
    await require_org(session, actor_id, org_id, OrganizationPermission.RECOVER_WORKSPACE_ADMIN)
    if await active_workspace_admin(session, workspace_id):
        raise ValueError("The workspace already has an active administrator")
    if not users[user_id].is_active or not await session.get(OrganizationMember, (org_id, user_id)):
        raise ValueError("Choose an active member of this organization")
    member = await session.get(WorkspaceMember, (workspace_id, user_id), populate_existing=True)
    if member is None:
        member = WorkspaceMember(workspace_id=workspace_id, organization_id=org_id, user_id=user_id)
        session.add(member)
    member.role = WorkspaceRole.ADMIN
    await session.flush()
