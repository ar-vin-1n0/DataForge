from datetime import UTC, datetime, timedelta
from ipaddress import ip_address
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.api.dependencies import (
    CSRF_COOKIE,
    DB,
    REFRESH_COOKIE,
    Cache,
    Current,
    RefreshCookie,
    require_json,
    unauthorized,
)
from app.core.config import settings
from app.core.redis import cache_revocations, rate_limit
from app.core.security import csrf_for, issue_access
from app.models import RefreshToken
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserResponse
from app.schemas.session import SessionResponse
from app.services import auth, refresh_tokens, sessions

router = APIRouter(prefix="/auth", tags=["authentication"])


def client_ip(request: Request) -> str | None:
    try:
        return str(ip_address(request.client.host)) if request.client else None
    except ValueError:
        return None


def token_response(response: Response, issued: tuple[str, RefreshToken]) -> TokenResponse:
    raw, row = issued
    access, seconds = issue_access(row.user_id, row.family_id, row.expires_at)
    max_age = max(0, int((row.expires_at - datetime.now(UTC)).total_seconds()))
    response.set_cookie(
        REFRESH_COOKIE, raw, max_age=max_age, secure=True, httponly=True, samesite="strict"
    )
    response.set_cookie(CSRF_COOKIE, csrf_for(raw), max_age=max_age, secure=True, samesite="strict")
    return TokenResponse(access_token=access, expires_in=seconds)


def clear_cookies(response: Response):
    response.delete_cookie(REFRESH_COOKIE, secure=True, httponly=True, samesite="strict")
    response.delete_cookie(CSRF_COOKIE, secure=True, samesite="strict")


@router.post(
    "/register", status_code=201, response_model=UserResponse, dependencies=[Depends(require_json)]
)
async def register(data: RegisterRequest, request: Request, db: DB, cache: Cache):
    await rate_limit(cache, "register", client_ip(request) or "unknown", 10)
    try:
        return await auth.register(db, data)
    except auth.DuplicateAccount as exc:
        raise HTTPException(409, "Username or email is already registered") from exc


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(require_json)])
async def login(data: LoginRequest, request: Request, response: Response, db: DB, cache: Cache):
    ip = client_ip(request)
    await rate_limit(cache, "login-ip", ip or "unknown", 30)
    await rate_limit(cache, "login-account", data.email.lower(), 10)
    issued = await auth.login(db, data, ip, request.headers.get("user-agent", "")[:512] or None)
    if issued is None:
        raise unauthorized()
    return token_response(response, issued)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(raw: RefreshCookie, request: Request, response: Response, db: DB, cache: Cache):
    await rate_limit(cache, "refresh", client_ip(request) or "unknown", 60)
    issued = await refresh_tokens.rotate_token_pair(
        db, raw, timedelta(days=settings.refresh_token_days)
    )
    if issued is None:
        raise unauthorized()
    return token_response(response, issued)


@router.post("/logout", status_code=204)
async def logout(raw: RefreshCookie, response: Response, db: DB, cache: Cache):
    sid = await refresh_tokens.logout_refresh_token(db, raw)
    if sid:
        await cache_revocations(cache, [sid])
    clear_cookies(response)


@router.post("/logout-all", status_code=204)
async def logout_all(current: Current, db: DB, cache: Cache, response: Response):
    ids = await sessions.revoke_devices(db, current.user.id)
    await db.commit()
    await cache_revocations(cache, ids, jti=current.claims.jti)
    clear_cookies(response)


@router.get("/me", response_model=UserResponse)
async def me(current: Current):
    return current.user


@router.get("/sessions", response_model=list[SessionResponse])
async def list_sessions(current: Current, db: DB):
    return await sessions.active_sessions(db, current.user.id)


@router.delete("/sessions/{id}", status_code=204)
async def revoke_device(id: UUID, current: Current, db: DB, cache: Cache, response: Response):
    try:
        ids = await sessions.revoke_devices(db, current.user.id, id)
    except LookupError as exc:
        raise HTTPException(404, "Unknown session") from exc
    await db.commit()
    this_device = id == current.claims.sid
    await cache_revocations(cache, ids, jti=current.claims.jti if this_device else None)
    if this_device:
        clear_cookies(response)
