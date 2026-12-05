from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    StringConstraints,
)

from app.schemas.otp import OTPConfirm

NewPassword = Annotated[SecretStr, Field(min_length=12, max_length=256)]


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: Annotated[EmailStr, Field(max_length=255)]
    username: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    password: NewPassword
    full_name: Annotated[str, Field(max_length=150)] | None = None


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: Annotated[EmailStr, Field(max_length=255)]
    password: Annotated[SecretStr, Field(min_length=1, max_length=256)]


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    username: str
    email: str
    full_name: str | None
    is_verified: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class EmailVerificationConfirm(OTPConfirm):
    pass


class EmailVerificationRequest(BaseModel):
    email: EmailStr = Field(max_length=255)


class PasswordResetRequest(EmailVerificationRequest):
    pass
