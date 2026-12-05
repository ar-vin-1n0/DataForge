from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.core.exceptions import Conflict
from app.core.permissions import (
    OrganizationPermission,
    Permission,
    permitted_organization_ids,
    permitted_workspace_ids,
)
from app.models import (
    OrganizationMember,
    Workspace,
    WorkspaceMember,
)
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
    visible = permitted_organization_ids(actor_id, OrganizationPermission.RECOVER_WORKSPACE_ADMIN)
    if not await session.scalar(
        select(Workspace.id).where(
            Workspace.id == workspace_id, Workspace.organization_id.in_(visible)
        )
    ):
        raise PermissionError()
    users = await lock_users(session, actor_id, user_id)
    workspace = await lock_workspace(session, workspace_id)
    org_id = workspace.organization_id
    await require_org(session, actor_id, org_id, OrganizationPermission.RECOVER_WORKSPACE_ADMIN)
    if await active_workspace_admin(session, workspace_id):
        raise Conflict("The workspace already has an active administrator")
    if not users[user_id].is_active or not await session.get(OrganizationMember, (org_id, user_id)):
        raise Conflict("Choose an active member of this organization")
    member = await session.get(WorkspaceMember, (workspace_id, user_id), populate_existing=True)
    if member is None:
        member = WorkspaceMember(workspace_id=workspace_id, organization_id=org_id, user_id=user_id)
        session.add(member)
    member.role = WorkspaceRole.ADMIN
    await session.flush()


def accessible_workspaces(actor_id):
    return select(Workspace).where(
        Workspace.id.in_(permitted_workspace_ids(actor_id, Permission.WORKSPACE_VIEW))
    )


async def list_workspaces(db, actor_id, limit, offset, organization_id=None, archived=None):
    query = accessible_workspaces(actor_id)
    if organization_id is not None:
        await require_org(db, actor_id, organization_id, OrganizationPermission.VIEW)
        query = query.where(Workspace.organization_id == organization_id)
    if archived is not None:
        query = query.where(Workspace.is_archived == archived)
    return (await db.scalars(query.order_by(Workspace.id).limit(limit).offset(offset))).all()


async def get_workspace(db, actor_id, workspace_id):
    workspace = await db.scalar(accessible_workspaces(actor_id).where(Workspace.id == workspace_id))
    if workspace is None:
        raise PermissionError()
    return workspace


async def update_workspace(db, actor_id, workspace_id, changes):
    await lock_users(db, actor_id)
    workspace = await lock_workspace(db, workspace_id)
    await require_workspace(db, actor_id, workspace_id, Permission.WORKSPACE_UPDATE)
    for key, value in changes.items():
        setattr(workspace, key, value)
    await db.flush()
    return workspace


async def list_workspace_members(db, actor_id, workspace_id, limit, offset):
    await require_workspace(db, actor_id, workspace_id, Permission.WORKSPACE_VIEW)
    query = (
        select(WorkspaceMember)
        .where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.workspace_id.in_(
                permitted_workspace_ids(actor_id, Permission.WORKSPACE_VIEW)
            ),
        )
        .order_by(WorkspaceMember.user_id)
    )
    return (await db.scalars(query.limit(limit).offset(offset))).all()
