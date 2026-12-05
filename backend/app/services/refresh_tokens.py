import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models import AuthSession, RefreshToken, User
from app.services.sessions import revoke_locked
from app.services.tenant_access import lock_users


def _new_token(
    user_id: UUID, family_id: UUID, lifetime: timedelta, deadline: datetime
) -> tuple[str, RefreshToken]:
    if lifetime <= timedelta(0):
        raise ValueError("Token lifetime must be positive")
    raw = secrets.token_urlsafe(32)
    return raw, RefreshToken(
        user_id=user_id,
        family_id=family_id,
        token_hash=hashlib.sha256(raw.encode()).hexdigest(),
        family_expires_at=deadline,
        expires_at=min(datetime.now(UTC) + lifetime, deadline),
    )


async def start_token_family(
    session: AsyncSession,
    user_id: UUID,
    lifetime: timedelta,
    *,
    absolute_lifetime: timedelta = timedelta(days=30),
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> tuple[str, RefreshToken]:
    """Start a session for an authenticated user in the caller's transaction."""
    if absolute_lifetime <= timedelta(0):
        raise ValueError("Absolute session lifetime must be positive")
    if not (await lock_users(session, user_id))[user_id].is_active:
        raise PermissionError("Active account required")
    raw, token = _new_token(user_id, uuid4(), lifetime, datetime.now(UTC) + absolute_lifetime)
    token.auth_session = AuthSession(
        id=token.family_id,
        user_id=user_id,
        ip_address=ip_address,
        user_agent=user_agent,
        expires_at=token.expires_at,
    )
    session.add(token)
    await session.flush()
    return raw, token


async def issue_refresh_token(
    session: AsyncSession,
    user_id: UUID,
    lifetime: timedelta,
    *,
    absolute_lifetime: timedelta = timedelta(days=30),
) -> str:
    raw, _ = await start_token_family(
        session, user_id, lifetime, absolute_lifetime=absolute_lifetime
    )
    return raw


async def _locked_token(session: AsyncSession, raw: str) -> RefreshToken | None:
    digest = hashlib.sha256(raw.encode()).hexdigest()
    # Rotation, logout and account deactivation serialize on the same principal.
    user_id = await session.scalar(
        select(User.id)
        .join(RefreshToken)
        .where(RefreshToken.token_hash == digest, User.is_active)
        .with_for_update(of=User)
    )
    if user_id is None:
        return None
    return await session.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == digest)
        .execution_options(populate_existing=True)
    )


async def logout_refresh_token(session: AsyncSession, raw: str) -> UUID | None:
    """Use a fresh session. Any generation identifies the family, including on retries."""
    async with session.begin():
        token = await _locked_token(session, raw)
        if token is not None:
            await revoke_locked(session, token.user_id, token.family_id)
            return token.family_id


async def rotate_token_pair(
    session: AsyncSession, raw: str, lifetime: timedelta
) -> tuple[str, RefreshToken] | None:
    """Use a fresh session. Commit replay revocation before returning a denial."""
    async with session.begin():
        token = await _locked_token(session, raw)
        if token is None:
            return None
        if token.used_at is not None or token.replaced_by_id is not None:
            await revoke_locked(session, token.user_id, token.family_id)
            return None
        now = datetime.now(UTC)
        if token.revoked_at is not None or now >= min(token.expires_at, token.family_expires_at):
            return None
        device = await session.get(AuthSession, token.family_id, populate_existing=True)
        if device.revoked_at is not None or device.expires_at <= now:
            return None
        raw, replacement = _new_token(
            token.user_id, token.family_id, lifetime, token.family_expires_at
        )
        session.add(replacement)
        await session.flush()
        device.last_used_at = now
        device.expires_at = replacement.expires_at
        token.used_at = now
        token.revoked_at = now
        token.replaced_by_id = replacement.id
        return raw, replacement


async def rotate_refresh_token(session: AsyncSession, raw: str, lifetime: timedelta) -> str | None:
    issued = await rotate_token_pair(session, raw, lifetime)
    return issued[0] if issued else None
