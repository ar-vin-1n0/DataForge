from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models import AuthSession, RefreshToken
from app.services.tenant_access import lock_users


async def active_sessions(db: AsyncSession, user_id: UUID):
    return (
        await db.scalars(
            select(AuthSession)
            .where(
                AuthSession.user_id == user_id,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > datetime.now(UTC),
            )
            .order_by(AuthSession.last_used_at.desc())
        )
    ).all()


async def revoke_locked(
    db: AsyncSession, user_id: UUID, session_id: UUID | None = None
) -> list[UUID]:
    """Caller holds the user's row lock through commit, as does refresh rotation."""
    now = datetime.now(UTC)
    devices = update(AuthSession).where(
        AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None)
    )
    tokens = update(RefreshToken).where(
        RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None)
    )
    if session_id is not None:
        devices = devices.where(AuthSession.id == session_id)
        tokens = tokens.where(RefreshToken.family_id == session_id)
    ids = list(await db.scalars(devices.values(revoked_at=now).returning(AuthSession.id)))
    await db.execute(tokens.values(revoked_at=now))
    return ids


async def revoke_devices(db: AsyncSession, user_id: UUID, session_id: UUID | None = None):
    await lock_users(db, user_id)
    if session_id is not None and not await db.scalar(
        select(AuthSession.id).where(AuthSession.id == session_id, AuthSession.user_id == user_id)
    ):
        raise LookupError("Unknown session")
    return await revoke_locked(db, user_id, session_id)
