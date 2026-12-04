from enum import StrEnum
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models import Organization, OrganizationMember, User, Workspace, WorkspaceMember
from app.models.enums import OrganizationRole, WorkspaceRole


class Permission(StrEnum):
    WORKSPACE_VIEW = "workspace:view"
    WORKSPACE_ARCHIVE = "workspace:archive"
    WORKSPACE_RESTORE = "workspace:restore"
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
        .join(Workspace, Workspace.id == WorkspaceMember.workspace_id)
        .where(
            WorkspaceMember.user_id == user_id,
            WorkspaceMember.workspace_id == workspace_id,
            User.is_active,
            Organization.is_active,
        )
    )
    if permission == Permission.WORKSPACE_RESTORE:
        query = query.where(Workspace.is_archived)
    elif permission not in _VIEWER:
        query = query.where(~Workspace.is_archived)
    if lock_for_write:
        # Keep the grant valid until the caller commits the authorized change.
        query = query.with_for_update(read=True)
    role = await session.scalar(query)
    return role is not None and permission in WORKSPACE_PERMISSIONS[role]


class OrganizationPermission(StrEnum):
    VIEW = "organization:view"
    UPDATE = "organization:update"
    CREATE_WORKSPACE = "workspace:create"
    MANAGE_MEMBERS = "organization:members"
    MANAGE_ADMINS = "organization:admins"
    MANAGE_OWNERS = "organization:owners"
    TRANSFER_OWNERSHIP = "organization:transfer"
    DEACTIVATE = "organization:deactivate"
    RESTORE = "organization:restore"
    RECOVER_WORKSPACE_ADMIN = "workspace:recover_admin"


ORGANIZATION_PERMISSIONS = {
    OrganizationRole.MEMBER: frozenset({OrganizationPermission.VIEW}),
    OrganizationRole.ADMIN: frozenset(
        {
            OrganizationPermission.VIEW,
            OrganizationPermission.UPDATE,
            OrganizationPermission.CREATE_WORKSPACE,
            OrganizationPermission.MANAGE_MEMBERS,
        }
    ),
    OrganizationRole.OWNER: frozenset(OrganizationPermission),
}


async def has_organization_permission(
    session: AsyncSession, user_id: UUID, organization_id: UUID, permission: OrganizationPermission
) -> bool:
    role = await session.scalar(
        select(OrganizationMember.role)
        .join(User, User.id == OrganizationMember.user_id)
        .join(Organization, Organization.id == OrganizationMember.organization_id)
        .where(
            OrganizationMember.user_id == user_id,
            OrganizationMember.organization_id == organization_id,
            User.is_active,
            Organization.is_active == (permission != OrganizationPermission.RESTORE),
        )
    )
    return role is not None and permission in ORGANIZATION_PERMISSIONS[role]
