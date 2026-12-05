import hmac
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, Header, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.core.permissions import Permission, has_workspace_permission
from app.core.redis import revoked
from app.core.security import AccessClaims, csrf_for, read_access
from app.database.connection import get_db
from app.models import AuthSession, User

DB = Annotated[AsyncSession, Depends(get_db)]
bearer = HTTPBearer(auto_error=False)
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
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Principal:
    if credentials is None:
        raise unauthorized()
    try:
        claims = read_access(credentials.credentials)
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


def workspace_access(permission: Permission):
    """Authorize the authenticated user against the workspace UUID in the route."""

    async def check(workspace_id: UUID, current: Current, db: DB) -> Principal:
        if not await has_workspace_permission(db, current.user.id, workspace_id, permission):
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
