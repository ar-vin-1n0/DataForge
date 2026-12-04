import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models import RefreshToken, User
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


async def issue_refresh_token(
    session: AsyncSession,
    user_id: UUID,
    lifetime: timedelta,
    *,
    absolute_lifetime: timedelta = timedelta(days=30),
) -> str:
    """Start a session for an authenticated user in the caller's transaction."""
    if absolute_lifetime <= timedelta(0):
        raise ValueError("Absolute session lifetime must be positive")
    if not (await lock_users(session, user_id))[user_id].is_active:
        raise PermissionError("Active account required")
    raw, token = _new_token(user_id, uuid4(), lifetime, datetime.now(UTC) + absolute_lifetime)
    session.add(token)
    await session.flush()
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


async def _revoke_family(session: AsyncSession, token: RefreshToken):
    await session.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == token.user_id,
            RefreshToken.family_id == token.family_id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC))
    )


async def logout_refresh_token(session: AsyncSession, raw: str) -> None:
    """Use a fresh session. Any generation identifies the family, including on retries."""
    async with session.begin():
        token = await _locked_token(session, raw)
        if token is not None:
            await _revoke_family(session, token)


async def rotate_refresh_token(session: AsyncSession, raw: str, lifetime: timedelta) -> str | None:
    """Use a fresh session. Commit replay revocation before returning a denial."""
    async with session.begin():
        token = await _locked_token(session, raw)
        if token is None:
            return None
        if token.replaced_by_id is not None:
            await _revoke_family(session, token)
            return None
        now = datetime.now(UTC)
        if token.revoked_at is not None or now >= min(token.expires_at, token.family_expires_at):
            return None
        raw, replacement = _new_token(
            token.user_id, token.family_id, lifetime, token.family_expires_at
        )
        session.add(replacement)
        await session.flush()
        token.revoked_at = now
        token.replaced_by_id = replacement.id
        return raw
