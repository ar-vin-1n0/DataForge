import hashlib
import hmac
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError
from pydantic import BaseModel

from app.core.config import settings

password_hash = PasswordHash.recommended()
_dummy_hash = password_hash.hash("timing-only dummy password")


def verify_password(password: str, encoded: str | None) -> bool:
    try:
        return password_hash.verify(password, encoded or _dummy_hash) and encoded is not None
    except UnknownHashError:
        return False


class AccessClaims(BaseModel):
    sub: UUID
    sid: UUID
    jti: UUID


def issue_access(user_id: UUID, session_id: UUID, deadline: datetime) -> tuple[str, int]:
    now = datetime.now(UTC)
    expires = min(now + timedelta(minutes=settings.jwt_access_minutes), deadline)
    token = jwt.encode(
        {
            "sub": str(user_id),
            "sid": str(session_id),
            "jti": str(uuid4()),
            "iat": now,
            "exp": expires,
            "iss": "dataforge",
            "aud": "dataforge-api",
            "token_use": "access",
        },
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    return token, max(0, int((expires - now).total_seconds()))


def read_access(token: str) -> AccessClaims:
    claims = jwt.decode(
        token,
        settings.jwt_secret.get_secret_value(),
        algorithms=["HS256"],
        audience="dataforge-api",
        issuer="dataforge",
        options={"require": ["sub", "sid", "jti", "iat", "exp", "token_use"]},
    )
    if claims["token_use"] != "access":
        raise ValueError("Invalid token use")
    return AccessClaims.model_validate(claims)


def csrf_for(raw: str) -> str:
    return hmac.new(
        settings.jwt_secret.get_secret_value().encode(), b"csrf:" + raw.encode(), hashlib.sha256
    ).hexdigest()
