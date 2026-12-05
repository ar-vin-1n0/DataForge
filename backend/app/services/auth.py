from datetime import UTC, datetime, timedelta

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.exceptions import InvalidChallenge
from app.core.security import password_hash, verify_password
from app.models import User
from app.schemas.auth import LoginRequest, RegisterRequest
from app.services import otp
from app.services.refresh_tokens import start_token_family


class DuplicateAccount(ValueError):
    pass


async def register(db: AsyncSession, data: RegisterRequest) -> User:
    encoded = await run_in_threadpool(password_hash.hash, data.password.get_secret_value())
    user = User(
        username=data.username,
        email=str(data.email),
        hashed_password=encoded,
        full_name=data.full_name,
    )
    try:
        async with db.begin():
            db.add(user)
            await db.flush()
    except IntegrityError as exc:
        if getattr(exc.orig, "sqlstate", None) != "23505":
            raise
        raise DuplicateAccount("Account already exists") from exc
    return user


async def authenticate(db: AsyncSession, data: LoginRequest) -> User | None:
    user = await db.scalar(
        select(User)
        .where(func.lower(func.btrim(User.email)) == func.lower(str(data.email)))
        .with_for_update()
    )
    valid = await run_in_threadpool(
        verify_password,
        data.password.get_secret_value(),
        user.hashed_password if user else None,
    )
    return user if valid and user and user.is_active else None


async def begin_login(db, cache, data, *, binding=""):
    user = await authenticate(db, data)
    if user is None or (settings.email_verification_required and not user.is_verified):
        raise InvalidChallenge()
    if settings.login_otp_required:
        challenge = await otp.issue(cache, otp.Purpose.LOGIN, user.email, user, binding=binding)
        return user, challenge
    return user, None


async def confirm_login(db, cache, data, *, binding=""):
    uid, version = await otp.consume(cache, otp.Purpose.LOGIN, data, binding=binding)
    user = await otp.locked_account(db, uid, version)
    if settings.email_verification_required and not user.is_verified:
        raise InvalidChallenge()
    return user


async def start_device(db, user, ip, agent):
    user.last_login_at = datetime.now(UTC)
    return await start_token_family(
        db,
        user.id,
        timedelta(days=settings.refresh_token_days),
        absolute_lifetime=timedelta(days=settings.session_max_days),
        ip_address=ip,
        user_agent=agent,
    )
