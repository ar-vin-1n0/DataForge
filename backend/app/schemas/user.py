from pydantic import BaseModel, ConfigDict, Field, SecretStr

from app.schemas.auth import NewPassword


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str | None = Field(max_length=150)


class AccountDeactivate(BaseModel):
    current_password: SecretStr = Field(min_length=1, max_length=256)


class PasswordChange(AccountDeactivate):
    new_password: NewPassword
