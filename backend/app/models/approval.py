from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from .timestamps import timestamp_now


class Approval(SQLModel, table=True):
    __tablename__ = "approvals"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    dataset_id: UUID = Field(foreign_key="datasets.id", ondelete="CASCADE", index=True)
    requested_by: UUID = Field(foreign_key="users.id")
    reviewed_by: UUID | None = Field(default=None, foreign_key="users.id")
    status: str = "pending"
    created_at: datetime = timestamp_now()
    columns: dict = Field(sa_type=JSONB)
    records: list = Field(sa_type=JSONB)
    version: int | None = None
    comment: str | None = None
