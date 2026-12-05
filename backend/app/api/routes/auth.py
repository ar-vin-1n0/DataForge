from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Request,
    Response,
)

from app.api.dependencies import (
    CSRF_COOKIE,
    DB,
    REFRESH_COOKIE,
    Cache,
    Current,
    RefreshCookie,
    client_ip,
    limit_login,
    require_json,
    unauthorized,
)
from app.core.config import settings
from app.core.redis import cache_revocations, rate_limit
from app.core.security import csrf_for, issue_access
from app.models import RefreshToken
from app.schemas.auth import (
    EmailVerificationConfirm,
    EmailVerificationRequest,
    LoginRequest,
    PasswordResetRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.schemas.otp import ChallengeResponse, OTPConfirm
from app.schemas.password_reset import PasswordResetConfirm, ResetTokenResponse
from app.schemas.session import SessionResponse
from app.services import (
    auth,
    email_verification,
    otp,
    password_reset,
    refresh_tokens,
    sessions,
)
from app.services.notifications import notification

router = APIRouter(prefix="/auth", tags=["authentication"])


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
    "/register",
    status_code=201,
    response_model=ChallengeResponse | UserResponse,
    dependencies=[Depends(require_json)],
)
async def register(data: RegisterRequest, request: Request, db: DB, cache: Cache):
    await rate_limit(cache, "register", client_ip(request) or "unknown", 10)
    try:
        user = await auth.register(db, data)
        if settings.email_verification_required:
            return await otp.issue(cache, otp.Purpose.SIGNUP, user.email, user)
        return user
    except auth.DuplicateAccount as exc:
        raise HTTPException(409, "Username or email is already registered") from exc


async def finish_device(db, user, request, response, background):
    issued = await auth.start_device(
        db, user, client_ip(request), request.headers.get("user-agent", "")[:512] or None
    )
    await db.commit()
    background.add_task(
        notification.alert,
        user.email,
        "New DataForge login",
        "A new device signed in to your DataForge account.",
    )
    return token_response(response, issued)


@router.post(
    "/login", response_model=ChallengeResponse | TokenResponse, dependencies=[Depends(require_json)]
)
async def login(
    data: LoginRequest,
    request: Request,
    response: Response,
    db: DB,
    cache: Cache,
    background: BackgroundTasks,
):
    await limit_login(cache, request, data.email)
    user, challenge = await auth.begin_login(db, cache, data)
    if challenge:
        return challenge
    return await finish_device(db, user, request, response, background)


@router.post("/login/confirm", response_model=TokenResponse, dependencies=[Depends(require_json)])
async def confirm_login(
    data: OTPConfirm,
    request: Request,
    response: Response,
    db: DB,
    cache: Cache,
    background: BackgroundTasks,
):
    user = await auth.confirm_login(db, cache, data)
    return await finish_device(db, user, request, response, background)


@router.post("/verify-email/request", response_model=ChallengeResponse)
async def request_verification(
    data: EmailVerificationRequest,
    request: Request,
    db: DB,
    cache: Cache,
    background: BackgroundTasks,
):
    await rate_limit(cache, "verify-ip", client_ip(request) or "unknown", 30)
    return await email_verification.request(db, cache, data.email, background)


@router.post("/verify-email/confirm", response_model=UserResponse)
async def verify_email(
    data: EmailVerificationConfirm, db: DB, cache: Cache, background: BackgroundTasks
):
    user = await email_verification.confirm(db, cache, data)
    background.add_task(
        notification.alert,
        user.email,
        "Welcome to DataForge",
        "Your email is verified. You can now sign in.",
    )
    return user


@router.post("/forgot-password", response_model=ChallengeResponse)
async def forgot_password(
    data: PasswordResetRequest, request: Request, db: DB, cache: Cache, background: BackgroundTasks
):
    await rate_limit(cache, "reset-ip", client_ip(request) or "unknown", 30)
    return await password_reset.request(db, cache, data.email, background)


@router.post("/forgot-password/verify", response_model=ResetTokenResponse)
async def verify_reset(data: OTPConfirm, db: DB, cache: Cache):
    return await password_reset.verify(db, cache, data)


@router.post("/reset-password", status_code=204)
async def reset_password(
    data: PasswordResetConfirm, db: DB, cache: Cache, background: BackgroundTasks
):
    user = await password_reset.reset(db, cache, data)
    background.add_task(
        notification.alert,
        user.email,
        "DataForge password changed",
        "Your password was reset and all devices were signed out.",
    )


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
