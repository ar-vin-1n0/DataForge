from datetime import UTC, datetime

from sqlalchemy import func
from sqlmodel import select

from app.models import User
from app.services import otp


async def find_active(db, email):
    return await db.scalar(
        select(User).where(
            func.lower(func.btrim(User.email)) == email.strip().lower(), User.is_active
        )
    )


async def request(db, cache, email, background):
    user = await find_active(db, email)
    return await otp.issue(
        cache,
        otp.Purpose.SIGNUP,
        email,
        user if user and not user.is_verified else None,
        background=background,
    )


async def confirm(db, cache, data):
    uid, version = await otp.consume(cache, otp.Purpose.SIGNUP, data)
    user = await otp.locked_account(db, uid, version)
    if not user.is_verified:
        user.is_verified = True
        user.email_verified_at = datetime.now(UTC)
    await db.commit()
    return user
