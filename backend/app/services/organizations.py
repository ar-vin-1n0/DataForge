from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.core.exceptions import Conflict
from app.core.permissions import OrganizationPermission, permitted_organization_ids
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


_UNSET = object()


async def update_organization(
    session: AsyncSession,
    actor_id: UUID,
    organization_id: UUID,
    name: str | None = None,
    description=_UNSET,
) -> Organization:
    await lock_users(session, actor_id)
    org = await lock_organization(session, organization_id)
    await require_org(session, actor_id, organization_id, OrganizationPermission.UPDATE)
    if name is not None:
        org.name = name
    if description is not _UNSET:
        org.description = description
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
    await require_org(session, actor_id, organization_id, OrganizationPermission.TRANSFER_OWNERSHIP)
    users = await lock_users(session, actor_id, successor_id)
    await lock_organization(session, organization_id)
    await require_org(session, actor_id, organization_id, OrganizationPermission.TRANSFER_OWNERSHIP)
    successor = await session.get(
        OrganizationMember, (organization_id, successor_id), populate_existing=True
    )
    if actor_id == successor_id or successor is None or not users[successor_id].is_active:
        raise Conflict("Choose another active organization member")
    owner = await session.get(
        OrganizationMember, (organization_id, actor_id), populate_existing=True
    )
    successor.role, owner.role = OrganizationRole.OWNER, OrganizationRole.ADMIN
    await session.flush()


def accessible_organizations(actor_id):
    return select(Organization).where(
        Organization.id.in_(permitted_organization_ids(actor_id, OrganizationPermission.VIEW))
    )


async def list_organizations(db, actor_id, limit, offset):
    query = accessible_organizations(actor_id).order_by(Organization.id).limit(limit).offset(offset)
    return (await db.scalars(query)).all()


async def get_organization(db, actor_id, organization_id):
    org = await db.scalar(
        accessible_organizations(actor_id).where(Organization.id == organization_id)
    )
    if org is None:
        raise PermissionError()
    return org


async def list_organization_members(db, actor_id, organization_id, limit, offset):
    await require_org(db, actor_id, organization_id, OrganizationPermission.VIEW)
    query = (
        select(OrganizationMember)
        .where(
            OrganizationMember.organization_id == organization_id,
            OrganizationMember.organization_id.in_(
                permitted_organization_ids(actor_id, OrganizationPermission.VIEW)
            ),
        )
        .order_by(OrganizationMember.user_id)
    )
    return (await db.scalars(query.limit(limit).offset(offset))).all()
