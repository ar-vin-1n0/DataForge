import base64
import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from urllib.parse import urlencode
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import EmailStr, SecretStr
from redis.exceptions import RedisError

from app.api.dependencies import DB, Cache, client_ip, limit_login
from app.core.config import settings
from app.core.security import issue_access
from app.models import AuthSession, User
from app.schemas.auth import LoginRequest, TokenResponse
from app.services.auth import authenticate

router = APIRouter(prefix="/oauth", tags=["OAuth2"])
CLIENT_ID = "dataforge-scalar"
CODE_TTL = 120
LOGIN_FORM = """<!doctype html><html lang="en"><meta charset="utf-8">
<title>Authorize Scalar · DataForge</title><main><h1>Authorize Scalar</h1>
<p>Sign in to let the DataForge API reference make requests with your workspace permissions.</p>
<form method="post"><label>Email <input type="email" name="email" autocomplete="username" required></label>
<label>Password <input type="password" name="password" autocomplete="current-password" required></label>
<button type="submit">Sign in and authorize</button></form></main></html>"""
PAGE_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
    "Referrer-Policy": "same-origin",
}


def authorization_request(
    client_id: str,
    redirect_uri: str,
    response_type: Literal["code"],
    code_challenge_method: Literal["S256"],
    code_challenge: Annotated[str, Query(pattern=r"^[A-Za-z0-9_-]{43}$")],
    state: Annotated[str, Query(min_length=1, max_length=512)],
    scope: str = "",
) -> str:
    if client_id != CLIENT_ID or redirect_uri != settings.oauth_redirect_uri or scope:
        raise HTTPException(400, "Invalid OAuth client, redirect URI or scope")
    return code_challenge


Challenge = Annotated[str, Depends(authorization_request)]


def grant_key(code: str, challenge: str) -> str:
    # Bind the lookup to the public client, exact callback and PKCE challenge.
    binding = f"{CLIENT_ID}\x00{settings.oauth_redirect_uri}\x00{code}\x00{challenge}"
    return "dataforge:oauth:code:" + hashlib.sha256(binding.encode()).hexdigest()


@router.get("/authorize", response_class=HTMLResponse)
async def authorize(challenge: Challenge):
    return HTMLResponse(LOGIN_FORM, headers=PAGE_HEADERS)


@router.post("/authorize", response_class=RedirectResponse, status_code=303)
async def approve(
    request: Request,
    challenge: Challenge,
    state: str,
    db: DB,
    cache: Cache,
    email: Annotated[EmailStr, Form(max_length=255)],
    password: Annotated[SecretStr, Form(min_length=1, max_length=256)],
):
    if request.headers.get("origin") != str(settings.oauth_public_origin).rstrip("/"):
        raise HTTPException(403, "Same-origin authorization required")
    await limit_login(cache, request, email)
    async with db.begin():
        user = await authenticate(db, LoginRequest(email=email, password=password))
        if user is None:
            raise HTTPException(401, "Invalid credentials")
        uid = str(user.id)
    code = secrets.token_urlsafe(32)
    try:
        await cache.set(grant_key(code, challenge), uid, ex=CODE_TTL)
    except RedisError as exc:
        raise HTTPException(503, "Authorization temporarily unavailable") from exc
    query = urlencode({"code": code, "state": state})
    return RedirectResponse(
        f"{settings.oauth_redirect_uri}?{query}",
        status_code=303,
        headers={"Referrer-Policy": "no-referrer"},
    )


@router.get("/callback", include_in_schema=False, response_class=HTMLResponse)
async def callback():
    # Scalar's opener reads the same-origin callback URL and verifies state.
    return HTMLResponse(
        "<title>DataForge authorization</title><p>You can close this window.</p>",
        headers={"Referrer-Policy": "no-referrer"},
    )


def token_error(error: str):
    return JSONResponse({"error": error}, status_code=400)


@router.post("/token", response_model=TokenResponse)
async def exchange(
    request: Request,
    db: DB,
    cache: Cache,
    grant_type: Annotated[str, Form()],
    client_id: Annotated[str, Form()],
    redirect_uri: Annotated[str, Form()],
    code: Annotated[str, Form(max_length=128)],
    code_verifier: Annotated[str, Form(pattern=r"^[A-Za-z0-9._~-]{43,128}$")],
):
    if grant_type != "authorization_code":
        return token_error("unsupported_grant_type")
    if client_id != CLIENT_ID or redirect_uri != settings.oauth_redirect_uri:
        return token_error("invalid_grant")
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(code_verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    try:
        uid = await cache.getdel(grant_key(code, challenge))
    except RedisError as exc:
        raise HTTPException(503, "Authorization temporarily unavailable") from exc
    if uid is None:
        return token_error("invalid_grant")
    async with db.begin():
        user = await db.get(User, UUID(uid), with_for_update=True)
        if user is None or not user.is_active:
            return token_error("invalid_grant")
        deadline = datetime.now(UTC) + timedelta(minutes=settings.jwt_access_minutes)
        device = AuthSession(
            user_id=user.id,
            expires_at=deadline,
            ip_address=client_ip(request),
            user_agent=request.headers.get("user-agent", "")[:512] or None,
        )
        db.add(device)
        await db.flush()
        access, ttl = issue_access(user.id, device.id, deadline)
    return TokenResponse(access_token=access, expires_in=ttl)
