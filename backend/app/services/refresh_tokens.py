import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models import RefreshToken, User


def _new_token(user_id: UUID, family_id: UUID, lifetime: timedelta) -> tuple[str, RefreshToken]:
    if lifetime <= timedelta(0):
        raise ValueError("Token lifetime must be positive")
    raw = secrets.token_urlsafe(32)
    return raw, RefreshToken(
        user_id=user_id,
        family_id=family_id,
        token_hash=hashlib.sha256(raw.encode()).hexdigest(),
        expires_at=datetime.now(UTC) + lifetime,
    )


async def issue_refresh_token(session: AsyncSession, user_id: UUID, lifetime: timedelta) -> str:
    """Start a session for an authenticated user in the caller's transaction."""
    raw, token = _new_token(user_id, uuid4(), lifetime)
    session.add(token)
    await session.flush()
    return raw


async def rotate_refresh_token(session: AsyncSession, raw: str, lifetime: timedelta) -> str | None:
    """Use a fresh session. Commit replay revocation before returning a denial."""
    digest = hashlib.sha256(raw.encode()).hexdigest()
    async with session.begin():
        # Lock the user across all generations so replay cannot race a later rotation.
        user_id = await session.scalar(
            select(User.id)
            .join(RefreshToken)
            .where(RefreshToken.token_hash == digest, User.is_active)
            .with_for_update(of=User)
        )
        if user_id is None:
            return None
        token = await session.scalar(
            select(RefreshToken)
            .where(RefreshToken.token_hash == digest)
            .execution_options(populate_existing=True)
        )
        if token is None:
            return None
        now = datetime.now(UTC)
        if token.replaced_by_id is not None:
            await session.execute(
                update(RefreshToken)
                .where(
                    RefreshToken.user_id == user_id,
                    RefreshToken.family_id == token.family_id,
                    RefreshToken.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )
            return None
        if token.revoked_at is not None or token.expires_at <= now:
            return None
        replacement_raw, replacement = _new_token(user_id, token.family_id, lifetime)
        session.add(replacement)
        await session.flush()
        token.revoked_at = now
        token.replaced_by_id = replacement.id
        return replacement_raw
