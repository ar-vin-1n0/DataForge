import base64
import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from urllib.parse import urlencode
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Form,
    HTTPException,
    Query,
    Request,
)
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import EmailStr, SecretStr
from redis.exceptions import RedisError

from app.api.dependencies import DB, Cache, client_ip, limit_login
from app.core.config import settings
from app.core.exceptions import InvalidChallenge
from app.core.security import issue_access
from app.models import AuthSession
from app.schemas.auth import LoginRequest, TokenResponse
from app.schemas.otp import OTPConfirm
from app.services import auth, otp
from app.services.notifications import notification

router = APIRouter(prefix="/oauth", tags=["OAuth2"])
CLIENT_ID = "dataforge-scalar"
CODE_TTL = 120
LOGIN_FORM = """<!doctype html><html lang="en"><meta charset="utf-8">
<title>Authorize Scalar · DataForge</title><main><h1>Authorize Scalar</h1>
<p>{instruction}</p>
<form method="post"><label>Email <input type="email" name="email" autocomplete="username" required></label>
<label>{label} <input type="password" name="password" autocomplete="{autocomplete}" required></label>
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
async def authorize(challenge: Challenge, challenge_id: UUID | None = None):
    if challenge_id:
        form = LOGIN_FORM.format(
            instruction="Enter your email and the one-time code sent to your inbox.",
            label="Email code",
            autocomplete="one-time-code",
        )
    else:
        form = LOGIN_FORM.format(
            instruction="Sign in to let the DataForge API reference make requests with your workspace permissions.",
            label="Password",
            autocomplete="current-password",
        )
    return HTMLResponse(form, headers=PAGE_HEADERS)


@router.post("/authorize", response_class=RedirectResponse, status_code=303)
async def approve(
    request: Request,
    challenge: Challenge,
    state: str,
    db: DB,
    cache: Cache,
    email: Annotated[EmailStr, Form(max_length=255)],
    password: Annotated[SecretStr, Form(min_length=1, max_length=256)],
    challenge_id: UUID | None = None,
):
    if request.headers.get("origin") != str(settings.oauth_public_origin).rstrip("/"):
        raise HTTPException(403, "Same-origin authorization required")
    binding = otp.digest(
        "scalar", challenge, state, settings.oauth_redirect_uri, str(email).lower()
    )
    async with db.begin():
        if challenge_id is None:
            await limit_login(cache, request, email)
            user, pending = await auth.begin_login(
                db, cache, LoginRequest(email=email, password=password), binding=binding
            )
            if pending:
                query = dict(request.query_params, challenge_id=str(pending.challenge_id))
                return RedirectResponse(
                    f"{request.url.path}?{urlencode(query)}", status_code=303, headers=PAGE_HEADERS
                )
        else:
            if len(password.get_secret_value()) != settings.otp_length:
                raise InvalidChallenge()
            user = await auth.confirm_login(
                db, cache, OTPConfirm(challenge_id=challenge_id, otp=password), binding=binding
            )
        grant = f"{user.id}:{otp.account_version(user)}"
    code = secrets.token_urlsafe(32)
    try:
        await cache.set(grant_key(code, challenge), grant, ex=CODE_TTL)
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
    background: BackgroundTasks,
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
        grant = await cache.getdel(grant_key(code, challenge))
    except RedisError as exc:
        raise HTTPException(503, "Authorization temporarily unavailable") from exc
    if grant is None:
        return token_error("invalid_grant")
    async with db.begin():
        uid, separator, version = grant.partition(":")
        if not separator:
            return token_error("invalid_grant")
        try:
            user = await otp.locked_account(db, UUID(uid), version)
        except InvalidChallenge:
            return token_error("invalid_grant")
        if settings.email_verification_required and not user.is_verified:
            return token_error("invalid_grant")
        deadline = datetime.now(UTC) + timedelta(minutes=settings.jwt_access_minutes)
        user.last_login_at = datetime.now(UTC)
        device = AuthSession(
            user_id=user.id,
            expires_at=deadline,
            ip_address=client_ip(request),
            user_agent=request.headers.get("user-agent", "")[:512] or None,
        )
        db.add(device)
        await db.flush()
        access, ttl = issue_access(user.id, device.id, deadline)
    background.add_task(
        notification.alert, user.email, "New DataForge login", "A device signed in through Scalar."
    )
    return TokenResponse(access_token=access, expires_in=ttl)
