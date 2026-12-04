from enum import StrEnum
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models import Organization, OrganizationMember, User, WorkspaceMember
from app.models.enums import OrganizationRole, WorkspaceRole


class Permission(StrEnum):
    WORKSPACE_VIEW = "workspace:view"
    WORKSPACE_UPDATE = "workspace:update"
    DATASET_READ = "dataset:read"
    DATASET_CREATE = "dataset:create"
    DATASET_UPDATE = "dataset:update"
    DATASET_DELETE = "dataset:delete"
    DATASET_PUBLISH = "dataset:publish"
    JOB_CREATE = "job:create"
    JOB_CANCEL = "job:cancel"
    PIPELINE_CREATE = "pipeline:create"
    PIPELINE_EXECUTE = "pipeline:execute"
    MEMBER_MANAGE = "member:manage"


_VIEWER = frozenset({Permission.WORKSPACE_VIEW, Permission.DATASET_READ})
_CONTRIBUTOR = _VIEWER | {
    Permission.DATASET_CREATE,
    Permission.JOB_CREATE,
    Permission.PIPELINE_EXECUTE,
}
_EDITOR = _CONTRIBUTOR | {Permission.DATASET_UPDATE, Permission.PIPELINE_CREATE}
WORKSPACE_PERMISSIONS = {
    WorkspaceRole.VIEWER: _VIEWER,
    WorkspaceRole.CONTRIBUTOR: _CONTRIBUTOR,
    WorkspaceRole.EDITOR: _EDITOR,
    WorkspaceRole.ADMIN: frozenset(Permission),
}


async def has_workspace_permission(
    session: AsyncSession,
    user_id: UUID,
    workspace_id: UUID,
    permission: Permission,
    *,
    lock_for_write: bool = False,
) -> bool:
    query = (
        select(WorkspaceMember.role)
        .join(User, User.id == WorkspaceMember.user_id)
        .join(Organization, Organization.id == WorkspaceMember.organization_id)
        .where(
            WorkspaceMember.user_id == user_id,
            WorkspaceMember.workspace_id == workspace_id,
            User.is_active,
            Organization.is_active,
        )
    )
    if lock_for_write:
        # Keep the grant valid until the caller commits the authorized change.
        query = query.with_for_update(read=True)
    role = await session.scalar(query)
    return role is not None and permission in WORKSPACE_PERMISSIONS[role]


async def can_manage_organization(
    session: AsyncSession, user_id: UUID, organization_id: UUID
) -> bool:
    role = await session.scalar(
        select(OrganizationMember.role)
        .join(User, User.id == OrganizationMember.user_id)
        .join(Organization, Organization.id == OrganizationMember.organization_id)
        .where(
            OrganizationMember.user_id == user_id,
            OrganizationMember.organization_id == organization_id,
            User.is_active,
            Organization.is_active,
        )
    )
    return role in {OrganizationRole.OWNER, OrganizationRole.ADMIN}
