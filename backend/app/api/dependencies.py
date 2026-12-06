import hmac
from dataclasses import dataclass
from datetime import UTC, datetime
from ipaddress import ip_address
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, Header, HTTPException, Query, Request
from fastapi.security import OAuth2AuthorizationCodeBearer
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.core.permissions import Permission, has_workspace_permission
from app.core.redis import rate_limit, revoked
from app.core.security import AccessClaims, csrf_for, read_access
from app.database.connection import get_db
from app.models import AuthSession, User

DB = Annotated[AsyncSession, Depends(get_db)]
bearer = OAuth2AuthorizationCodeBearer(
    authorizationUrl="api/v1/oauth/authorize",
    tokenUrl="api/v1/oauth/token",
    scheme_name="DataForgeOAuth2",
    auto_error=False,
)
REFRESH_COOKIE = "__Host-dataforge-refresh"
CSRF_COOKIE = "__Host-dataforge-csrf"


def get_cache(request: Request) -> Redis:
    return request.app.state.redis


Cache = Annotated[Redis, Depends(get_cache)]


def unauthorized() -> HTTPException:
    return HTTPException(
        401, "Invalid or expired credentials", headers={"WWW-Authenticate": "Bearer"}
    )


@dataclass
class Principal:
    user: User
    claims: AccessClaims


async def current_principal(
    db: DB,
    cache: Cache,
    token: Annotated[str | None, Depends(bearer)],
) -> Principal:
    if not token:
        raise unauthorized()
    try:
        claims = read_access(token)
    except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError) as exc:
        raise unauthorized() from exc
    if await revoked(cache, claims.sid, claims.jti):
        raise unauthorized()
    user = await db.scalar(
        select(User)
        .join(AuthSession)
        .where(
            User.id == claims.sub,
            User.is_active,
            AuthSession.id == claims.sid,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > datetime.now(UTC),
        )
    )
    if user is None:
        raise unauthorized()
    return Principal(user, claims)


Current = Annotated[Principal, Depends(current_principal)]


def workspace_access(permission: Permission, *, lock_for_write: bool = False):
    """Authorize the authenticated user against the workspace UUID in the route."""

    async def check(workspace_id: UUID, current: Current, db: DB) -> Principal:
        if not await has_workspace_permission(
            db, current.user.id, workspace_id, permission, lock_for_write=lock_for_write
        ):
            raise HTTPException(403, "Workspace permission required")
        return current

    return check


def csrf_refresh_cookie(
    request: Request, x_csrf_token: Annotated[str | None, Header()] = None
) -> str:
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        raise unauthorized()
    if not x_csrf_token or not hmac.compare_digest(csrf_for(raw).encode(), x_csrf_token.encode()):
        raise HTTPException(403, "Invalid CSRF token")
    return raw


RefreshCookie = Annotated[str, Depends(csrf_refresh_cookie)]


def require_json(request: Request) -> None:
    # Prevent cross-origin HTML form submissions from creating a login session.
    if (
        request.headers.get("content-type", "").partition(";")[0].strip().lower()
        != "application/json"
    ):
        raise HTTPException(415, "Use application/json")


def client_ip(request: Request) -> str | None:
    try:
        return str(ip_address(request.client.host)) if request.client else None
    except ValueError:
        return None


async def limit_login(cache: Redis, request: Request, email: str):
    await rate_limit(cache, "login-ip", client_ip(request) or "unknown", 30)
    await rate_limit(cache, "login-account", email.lower(), 10)


class Pagination:
    def __init__(
        self,
        limit: Annotated[int, Query(ge=1, le=100)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
    ):
        self.limit = limit
        self.offset = offset


Page = Annotated[Pagination, Depends()]
