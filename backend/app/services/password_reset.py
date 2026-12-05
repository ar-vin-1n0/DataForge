import secrets
from uuid import UUID

from app.core.config import settings
from app.core.exceptions import InvalidChallenge
from app.core.redis import cache_revocations
from app.schemas.password_reset import ResetTokenResponse
from app.services import accounts, otp
from app.services.email_verification import find_active


async def request(db, cache, email, background):
    user = await find_active(db, email)
    return await otp.issue(
        cache,
        otp.Purpose.PASSWORD_RESET,
        email,
        user if user and user.is_verified else None,
        background=background,
    )


async def verify(db, cache, data):
    uid, version = await otp.consume(cache, otp.Purpose.PASSWORD_RESET, data)
    user = await otp.locked_account(db, uid, version)
    if not user.is_verified:
        raise InvalidChallenge()
    token = secrets.token_urlsafe(32)
    ttl = settings.password_reset_expiry_seconds
    await cache.set("auth:reset:" + otp.digest("reset", token), f"{uid}:{version}", ex=ttl)
    return ResetTokenResponse(reset_token=token, expires_in=ttl)


async def reset(db, cache, data):
    record = await cache.getdel(
        "auth:reset:" + otp.digest("reset", data.reset_token.get_secret_value())
    )
    if not record:
        raise InvalidChallenge()
    uid, version = record.split(":")
    user = await otp.locked_account(db, UUID(uid), version)
    if not user.is_verified:
        raise InvalidChallenge()
    ids = await accounts.replace_password(db, user, data.new_password)
    await db.commit()
    await cache_revocations(cache, ids)
    return user
