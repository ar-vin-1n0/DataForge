from pathlib import Path

from pydantic import Field, HttpUrl, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

ROOT_DIR = Path(__file__).resolve().parents[3]

_base_config = SettingsConfigDict(
    env_file=ROOT_DIR / ".env",
    env_ignore_empty=True,
    extra="ignore",
)


class Settings(BaseSettings):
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
