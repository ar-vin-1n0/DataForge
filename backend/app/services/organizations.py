from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import OrganizationPermission
from app.models import Organization, OrganizationMember
from app.models.enums import OrganizationRole
from app.services.tenant_access import lock_organization, lock_users, require_org


async def create_organization(
    session: AsyncSession, actor_id: UUID, name: str, slug: str, description: str | None = None
) -> Organization:
    users = await lock_users(session, actor_id)
    if not users[actor_id].is_active:
        raise PermissionError("Active account required")
    org = Organization(created_by=actor_id, name=name, slug=slug, description=description)
    session.add(OrganizationMember(organization=org, user_id=actor_id, role=OrganizationRole.OWNER))
    await session.flush()
    return org


async def update_organization(
    session: AsyncSession, actor_id: UUID, organization_id: UUID, name: str, description: str | None
) -> Organization:
    await lock_users(session, actor_id)
    org = await lock_organization(session, organization_id)
    await require_org(session, actor_id, organization_id, OrganizationPermission.UPDATE)
    org.name, org.description = name, description
    await session.flush()
    return org


async def set_organization_active(
    session: AsyncSession, actor_id: UUID, organization_id: UUID, active: bool
):
    await lock_users(session, actor_id)
    org = await lock_organization(session, organization_id)
    permission = OrganizationPermission.RESTORE if active else OrganizationPermission.DEACTIVATE
    await require_org(session, actor_id, organization_id, permission)
    org.is_active = active
    await session.flush()


async def transfer_ownership(
    session: AsyncSession, actor_id: UUID, organization_id: UUID, successor_id: UUID
):
    users = await lock_users(session, actor_id, successor_id)
    await lock_organization(session, organization_id)
    await require_org(session, actor_id, organization_id, OrganizationPermission.TRANSFER_OWNERSHIP)
    successor = await session.get(
        OrganizationMember, (organization_id, successor_id), populate_existing=True
    )
    if actor_id == successor_id or successor is None or not users[successor_id].is_active:
        raise ValueError("Choose another active organization member")
    owner = await session.get(
        OrganizationMember, (organization_id, actor_id), populate_existing=True
    )
    successor.role, owner.role = OrganizationRole.OWNER, OrganizationRole.ADMIN
    await session.flush()
