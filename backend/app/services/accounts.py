from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select
from starlette.concurrency import run_in_threadpool

from app.core.security import password_hash, verify_password
from app.models import OrganizationMember
from app.models.enums import OrganizationRole
from app.services.memberships import protect_admin_memberships, protect_owner
from app.services.sessions import revoke_locked
from app.services.tenant_access import lock_organization, lock_users


async def deactivate_account(session: AsyncSession, actor_id: UUID):
    """Deactivate the authenticated account in the caller's transaction."""
    user = (await lock_users(session, actor_id))[actor_id]
    if not user.is_active:
        return []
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
    ids = await revoke_locked(session, actor_id)
    await session.flush()
    return ids


async def update_profile(db, actor_id, full_name):
    user = (await lock_users(db, actor_id))[actor_id]
    if not user.is_active:
        raise PermissionError()
    user.full_name = full_name
    await db.flush()
    return user


async def check_password(db, actor_id, current_password):
    user = (await lock_users(db, actor_id))[actor_id]
    if not user.is_active or not await run_in_threadpool(
        verify_password, current_password.get_secret_value(), user.hashed_password
    ):
        raise PermissionError()
    return user


async def replace_password(db, user, new_password):
    user.hashed_password = await run_in_threadpool(
        password_hash.hash, new_password.get_secret_value()
    )
    user.password_changed_at = datetime.now(UTC)
    return await revoke_locked(db, user.id)


async def change_password(db, actor_id, data):
    user = await check_password(db, actor_id, data.current_password)
    return await replace_password(db, user, data.new_password)
