from pathlib import Path

from pydantic import (
    EmailStr,
    Field,
    HttpUrl,
    SecretStr,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

ROOT_DIR = Path(__file__).resolve().parents[3]

_base_config = SettingsConfigDict(
    env_file=ROOT_DIR / ".env",
    env_ignore_empty=True,
    extra="ignore",
)


class Settings(BaseSettings):
    celery_broker_url: str = "redis://localhost:6379/1"
    webhook_destinations: SecretStr = SecretStr("{}")
    ingestion_connectors: SecretStr = SecretStr("{}")
    model_config = _base_config

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str
    postgres_user: str
    postgres_password: SecretStr

    jwt_secret: SecretStr = Field(min_length=32)
    jwt_access_minutes: int = Field(default=15, gt=0)
    refresh_token_days: int = Field(default=7, gt=0)
    session_max_days: int = Field(default=30, gt=0)
    redis_url: str = "redis://localhost:6379/0"

    smtp_host: str = "mailpit"
    smtp_port: int = Field(default=1025, ge=1, le=65535)
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from_email: EmailStr = "notifications@example.com"
    smtp_from_name: str = "DataForge"
    smtp_use_tls: bool = False
    otp_secret: SecretStr = Field(min_length=32)
    otp_length: int = Field(default=6, ge=6, le=10)
    otp_expiry_seconds: int = Field(default=300, gt=0)
    otp_max_attempts: int = Field(default=5, gt=0)
    otp_resend_cooldown: int = Field(default=60, gt=0)
    otp_max_sends_per_hour: int = Field(default=5, gt=0)
    password_reset_expiry_seconds: int = Field(default=300, gt=0)
    email_verification_required: bool = True
    login_otp_required: bool = True

    @model_validator(mode="after")
    def validate_secrets(self):
        if self.otp_secret == self.jwt_secret:
            raise ValueError("Generate independent JWT and OTP secrets")
        if self.smtp_username and (not self.smtp_password or not self.smtp_use_tls):
            raise ValueError("Authenticated SMTP requires a password and STARTTLS")
        return self

    oauth_public_origin: HttpUrl = HttpUrl("http://127.0.0.1:8002")

    @field_validator("oauth_public_origin")
    @classmethod
    def validate_oauth_origin(cls, url: HttpUrl) -> HttpUrl:
        if url.username or url.password or url.path != "/" or url.query or url.fragment:
            raise ValueError("OAUTH_PUBLIC_ORIGIN must contain only an origin")
        if url.scheme != "https" and url.host not in {"localhost", "127.0.0.1", "[::1]"}:
            raise ValueError("OAUTH_PUBLIC_ORIGIN requires HTTPS outside loopback")
        return url

    @property
    def oauth_redirect_uri(self) -> str:
        return f"{self.oauth_public_origin}api/v1/oauth/callback"

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+asyncpg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


settings = Settings()
