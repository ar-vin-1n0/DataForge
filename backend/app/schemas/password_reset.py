from pydantic import BaseModel, Field, SecretStr

from app.schemas.auth import NewPassword


class PasswordResetConfirm(BaseModel):
    reset_token: SecretStr = Field(min_length=32, max_length=128)
    new_password: NewPassword


class ResetTokenResponse(BaseModel):
    reset_token: str
    expires_in: int
