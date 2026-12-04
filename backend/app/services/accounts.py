from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models import OrganizationMember, RefreshToken
from app.models.enums import OrganizationRole
from app.services.memberships import protect_admin_memberships, protect_owner
from app.services.tenant_access import lock_organization, lock_users


async def deactivate_account(session: AsyncSession, actor_id: UUID):
    """Deactivate the authenticated account in the caller's transaction."""
    user = (await lock_users(session, actor_id))[actor_id]
    if not user.is_active:
        return
    org_ids = await session.scalars(
        select(OrganizationMember.organization_id)
        .where(OrganizationMember.user_id == actor_id)
        .order_by(OrganizationMember.organization_id)
    )
    for org_id in org_ids:
        await lock_organization(session, org_id)
        membership = await session.get(
            OrganizationMember, (org_id, actor_id), populate_existing=True
        )
        if membership.role == OrganizationRole.OWNER:
            await protect_owner(session, org_id, actor_id)
        await protect_admin_memberships(session, org_id, actor_id)
    user.is_active = False
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == actor_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    await session.flush()
