from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.core.permissions import Permission, has_workspace_permission
from app.models import OrganizationMember, Workspace, WorkspaceMember
from app.models.enums import WorkspaceRole


async def grant_workspace_membership(
    session: AsyncSession, actor_id: UUID, workspace_id: UUID, user_id: UUID, role: WorkspaceRole
) -> WorkspaceMember:
    """Grant an existing organization member a workspace role in the caller's transaction."""
    if not await has_workspace_permission(
        session, actor_id, workspace_id, Permission.MEMBER_MANAGE, lock_for_write=True
    ):
        raise PermissionError("Workspace member management permission required")
    organization_id = await session.scalar(
        select(OrganizationMember.organization_id)
        .join(Workspace, Workspace.organization_id == OrganizationMember.organization_id)
        .where(Workspace.id == workspace_id, OrganizationMember.user_id == user_id)
    )
    if organization_id is None:
        raise ValueError("The user must first join the workspace's organization")
    membership = WorkspaceMember(
        organization_id=organization_id, workspace_id=workspace_id, user_id=user_id, role=role
    )
    session.add(membership)
    await session.flush()
    return membership
