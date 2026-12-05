import hashlib
from uuid import UUID

from fastapi import HTTPException
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import settings


def connect_redis() -> Redis:
    return Redis.from_url(
        settings.redis_url, socket_connect_timeout=1, socket_timeout=1, decode_responses=True
    )


async def revoked(cache: Redis, sid: UUID, jti: UUID) -> bool:
    try:
        return any(await cache.mget(f"dataforge:revoked:sid:{sid}", f"dataforge:revoked:jti:{jti}"))
    except RedisError:
        return False  # The caller always checks PostgreSQL on a miss.


async def cache_revocations(cache: Redis, ids: list[UUID], *, jti: UUID | None = None):
    keys = [f"dataforge:revoked:sid:{sid}" for sid in ids]
    if jti:
        keys.append(f"dataforge:revoked:jti:{jti}")
    try:
        async with cache.pipeline(transaction=False) as pipe:
            for key in keys:
                pipe.set(key, "1", ex=settings.jwt_access_minutes * 60)
            await pipe.execute()
    except RedisError:
        pass  # Revocation was already committed to PostgreSQL.


_WINDOW = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
return {count, redis.call('TTL', KEYS[1])}
"""


async def rate_limit(cache: Redis, bucket: str, identity: str, limit: int, seconds: int = 60):
    key = hashlib.sha256(identity.encode()).hexdigest()
    try:
        count, ttl = await cache.eval(_WINDOW, 1, f"dataforge:auth:{bucket}:{key}", seconds)
    except RedisError as exc:
        raise HTTPException(503, "Authentication temporarily unavailable") from exc
    if count > limit:
        raise HTTPException(429, "Too many requests", headers={"Retry-After": str(max(1, ttl))})
