from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.core.exceptions import Conflict
from app.core.permissions import OrganizationPermission, Permission
from app.models import OrganizationMember, User, WorkspaceMember
from app.models.enums import OrganizationRole, WorkspaceRole
from app.services.tenant_access import (
    lock_organization,
    lock_users,
    lock_workspace,
    require_org,
    require_workspace,
)

ORG_ROLE_PERMISSION = {
    OrganizationRole.MEMBER: OrganizationPermission.MANAGE_MEMBERS,
    OrganizationRole.ADMIN: OrganizationPermission.MANAGE_ADMINS,
    OrganizationRole.OWNER: OrganizationPermission.MANAGE_OWNERS,
}


async def protect_owner(session: AsyncSession, org_id: UUID, user_id: UUID):
    other = await session.scalar(
        select(OrganizationMember.user_id)
        .join(User)
        .where(
            OrganizationMember.organization_id == org_id,
            OrganizationMember.user_id != user_id,
            OrganizationMember.role == OrganizationRole.OWNER,
            User.is_active,
        )
        .limit(1)
    )
    if other is None:
        raise Conflict("The organization needs another active owner")


async def active_workspace_admin(
    session: AsyncSession, workspace_id: UUID, *, excluding: UUID | None = None
):
    query = (
        select(WorkspaceMember.user_id)
        .join(User)
        .where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.role == WorkspaceRole.ADMIN,
            User.is_active,
        )
    )
    if excluding is not None:
        query = query.where(WorkspaceMember.user_id != excluding)
    return await session.scalar(query.limit(1))


async def protect_workspace_admin(session: AsyncSession, workspace_id: UUID, user_id: UUID):
    if await active_workspace_admin(session, workspace_id, excluding=user_id) is None:
        raise Conflict("The workspace needs another active administrator")


async def protect_admin_memberships(session: AsyncSession, org_id: UUID, user_id: UUID):
    workspaces = await session.scalars(
        select(WorkspaceMember.workspace_id).where(
            WorkspaceMember.organization_id == org_id,
            WorkspaceMember.user_id == user_id,
            WorkspaceMember.role == WorkspaceRole.ADMIN,
        )
    )
    for wid in workspaces:
        await protect_workspace_admin(session, wid, user_id)


async def grant_organization_membership(
    session: AsyncSession,
    actor_id: UUID,
    organization_id: UUID,
    user_id: UUID,
    role: OrganizationRole,
) -> OrganizationMember:
    await require_org(session, actor_id, organization_id, ORG_ROLE_PERMISSION[role])
    users = await lock_users(session, actor_id, user_id)
    await lock_organization(session, organization_id)
    await require_org(session, actor_id, organization_id, ORG_ROLE_PERMISSION[role])
    if not users[user_id].is_active:
        raise Conflict("Inactive member")
    if await session.get(OrganizationMember, (organization_id, user_id)):
        raise Conflict("Already an organization member")
    membership = OrganizationMember(organization_id=organization_id, user_id=user_id, role=role)
    session.add(membership)
    await session.flush()
    return membership


async def change_organization_membership(
    session: AsyncSession,
    actor_id: UUID,
    organization_id: UUID,
    user_id: UUID,
    role: OrganizationRole | None,
):
    """Pass None to remove a membership and its workspace memberships."""
    await require_org(session, actor_id, organization_id, OrganizationPermission.MANAGE_MEMBERS)
    users = await lock_users(session, actor_id, user_id)
    await lock_organization(session, organization_id)
    member = await session.get(
        OrganizationMember, (organization_id, user_id), populate_existing=True
    )
    if member is None:
        raise Conflict("Unknown organization membership")
    await require_org(session, actor_id, organization_id, ORG_ROLE_PERMISSION[member.role])
    if role is not None:
        await require_org(session, actor_id, organization_id, ORG_ROLE_PERMISSION[role])
        if not users[user_id].is_active:
            raise Conflict("Inactive member")
    if member.role == OrganizationRole.OWNER and role != member.role:
        await protect_owner(session, organization_id, user_id)
    if role is None:
        await protect_admin_memberships(session, organization_id, user_id)
        await session.delete(member)
    else:
        member.role = role
    await session.flush()


async def grant_workspace_membership(
    session: AsyncSession, actor_id: UUID, workspace_id: UUID, user_id: UUID, role: WorkspaceRole
) -> WorkspaceMember:
    users = await lock_users(session, actor_id, user_id)
    workspace = await lock_workspace(session, workspace_id)
    await require_workspace(session, actor_id, workspace_id, Permission.MEMBER_MANAGE)
    if not users[user_id].is_active or not await session.get(
        OrganizationMember, (workspace.organization_id, user_id)
    ):
        raise Conflict("The user must be active and belong to the workspace's organization")
    if await session.get(WorkspaceMember, (workspace_id, user_id)):
        raise Conflict("Already a workspace member")
    member = WorkspaceMember(
        organization_id=workspace.organization_id,
        workspace_id=workspace_id,
        user_id=user_id,
        role=role,
    )
    session.add(member)
    await session.flush()
    return member


async def change_workspace_membership(
    session: AsyncSession,
    actor_id: UUID,
    workspace_id: UUID,
    user_id: UUID,
    role: WorkspaceRole | None,
):
    """Workspace admins may grant any workspace role. None removes the member."""
    users = await lock_users(session, actor_id, user_id)
    await lock_workspace(session, workspace_id)
    await require_workspace(session, actor_id, workspace_id, Permission.MEMBER_MANAGE)
    member = await session.get(WorkspaceMember, (workspace_id, user_id), populate_existing=True)
    if member is None:
        raise Conflict("Unknown workspace membership")
    if member.role == WorkspaceRole.ADMIN and role != member.role:
        await protect_workspace_admin(session, workspace_id, user_id)
    if role is None:
        await session.delete(member)
    else:
        if not users[user_id].is_active:
            raise Conflict("Inactive member")
        member.role = role
    await session.flush()
