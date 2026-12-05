"""Short-lived challenges. Redis serializes attempt counting and one-time consumption."""

import hashlib
import hmac
import logging
import secrets
from enum import StrEnum
from uuid import UUID, uuid4

from fastapi import HTTPException
from redis.asyncio import Redis

from app.core.config import settings
from app.core.exceptions import DeliveryUnavailable, InvalidChallenge
from app.models import User
from app.schemas.otp import ChallengeResponse, OTPConfirm
from app.services.notifications import notification


class Purpose(StrEnum):
    SIGNUP = "signup"
    LOGIN = "login"
    PASSWORD_RESET = "password_reset"


# Reserve both quotas together, before sending. Unauthenticated recovery requests cannot exhaust the login quota.
_RESERVE = """
local delay = redis.call('TTL', KEYS[1])
if delay >= 0 then return math.max(delay, 1) end
if tonumber(redis.call('GET', KEYS[2]) or '0') >= tonumber(ARGV[2]) then
    return math.max(redis.call('TTL', KEYS[2]), 1)
end
redis.call('SET', KEYS[1], '1', 'EX', ARGV[1])
if redis.call('INCR', KEYS[2]) == 1 then redis.call('EXPIRE', KEYS[2], 3600) end
return 0
"""

_CONSUME = """
local digest = redis.call('HGET', KEYS[1], 'digest')
if not digest then return nil end
if digest ~= ARGV[1] then
    if redis.call('HINCRBY', KEYS[1], 'remaining', -1) <= 0 then redis.call('DEL', KEYS[1]) end
    return nil
end
local result = redis.call('HMGET', KEYS[1], 'user', 'version')
redis.call('DEL', KEYS[1])
return result
"""


def digest(*parts) -> str:
    return hmac.new(
        settings.otp_secret.get_secret_value().encode(),
        "\0".join(map(str, parts)).encode(),
        hashlib.sha256,
    ).hexdigest()


def account_version(user):
    return digest("account", user.id, user.hashed_password, user.email)


async def issue(
    cache: Redis, purpose: Purpose, address: str, user: User | None, *, binding="", background=None
) -> ChallengeResponse:
    identity = digest("address", address.strip().lower())
    retry = await cache.eval(
        _RESERVE,
        2,
        f"auth:otp:cooldown:{purpose}:{identity}",
        f"auth:otp:hour:{purpose}:{identity}",
        settings.otp_resend_cooldown,
        settings.otp_max_sends_per_hour,
    )
    challenge = ChallengeResponse(challenge_id=uuid4(), expires_in=settings.otp_expiry_seconds)
    if retry and background is not None:
        return challenge
    if retry:
        raise HTTPException(
            429, "Too many verification requests", headers={"Retry-After": str(retry)}
        )
    if user is None:
        return challenge
    code = "".join(secrets.choice("0123456789") for _ in range(settings.otp_length))
    key = f"auth:otp:{purpose}:{challenge.challenge_id}"
    record = {
        "user": str(user.id),
        "version": account_version(user),
        "remaining": settings.otp_max_attempts,
        "digest": digest(key, binding, code),
    }
    async with cache.pipeline() as pipe:
        await pipe.hset(key, mapping=record).expire(key, challenge.expires_in).execute()
    if background is None:
        await notification.verification(user.email, purpose, code, bool(binding))
    else:
        background.add_task(_deliver_private_challenge, user.email, purpose, code)
    return challenge


async def _deliver_private_challenge(address, purpose, code):
    try:
        await notification.verification(address, purpose, code)
    except DeliveryUnavailable:
        logging.getLogger(__name__).warning("Could not deliver verification code")


async def consume(cache, purpose, data: OTPConfirm, *, binding=""):
    key = f"auth:otp:{purpose}:{data.challenge_id}"
    result = await cache.eval(_CONSUME, 1, key, digest(key, binding, data.otp.get_secret_value()))
    if not result:
        raise InvalidChallenge()
    return UUID(result[0]), result[1]


async def locked_account(db, uid, version):
    user = await db.get(User, uid, with_for_update=True, populate_existing=True)
    if not user or not user.is_active or not hmac.compare_digest(account_version(user), version):
        raise InvalidChallenge()
    return user
