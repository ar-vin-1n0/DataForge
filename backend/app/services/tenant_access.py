"""Serialize tenant changes in caller-owned transactions under PostgreSQL READ COMMITTED."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.core.exceptions import Conflict
from app.core.permissions import (
    OrganizationPermission,
    Permission,
    has_organization_permission,
    has_workspace_permission,
)
from app.models import Organization, User, Workspace


async def lock_users(session: AsyncSession, *ids: UUID) -> dict[UUID, User]:
    """Lock principals in UUID order before locking any tenant rows."""
    users = (
        await session.scalars(
            select(User)
            .where(User.id.in_(ids))
            .order_by(User.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).all()
    if len(users) != len(set(ids)):
        raise Conflict("Unknown user")
    return {user.id: user for user in users}


async def lock_organization(session: AsyncSession, organization_id: UUID) -> Organization:
    org = await session.get(
        Organization, organization_id, with_for_update=True, populate_existing=True
    )
    if org is None:
        raise PermissionError()
    return org


async def lock_workspace(session: AsyncSession, workspace_id: UUID) -> Workspace:
    org_id = await session.scalar(
        select(Workspace.organization_id).where(Workspace.id == workspace_id)
    )
    if org_id is None:
        raise PermissionError()
    await lock_organization(session, org_id)
    return await session.get(Workspace, workspace_id, populate_existing=True)


async def require_org(
    session: AsyncSession, actor_id: UUID, org_id: UUID, permission: OrganizationPermission
):
    if not await has_organization_permission(session, actor_id, org_id, permission):
        raise PermissionError(f"Permission required: {permission.value}")


async def require_workspace(
    session: AsyncSession, actor_id: UUID, workspace_id: UUID, permission: Permission
):
    if not await has_workspace_permission(session, actor_id, workspace_id, permission):
        raise PermissionError(f"Permission required: {permission.value}")
