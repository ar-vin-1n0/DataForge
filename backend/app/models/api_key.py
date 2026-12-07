from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from .timestamps import timestamp_now


class ApiKey(SQLModel, table=True):
    __tablename__ = "api_keys"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    dataset_id: UUID = Field(foreign_key="datasets.id", ondelete="CASCADE", index=True)
    name: str
    digest: str = Field(unique=True, repr=False)
    scopes: list[str] = Field(sa_type=JSONB)
    created_by: UUID = Field(foreign_key="users.id")
    created_at: datetime = timestamp_now()
    expires_at: datetime = Field(sa_type=DateTime(timezone=True))
    revoked: bool = False
