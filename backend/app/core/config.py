from pathlib import Path

from pydantic import Field, SecretStr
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
