from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from .timestamps import timestamp_now


class DatasetSnapshot(SQLModel, table=True):
    __tablename__ = "dataset_snapshots"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    __table_args__ = (UniqueConstraint("dataset_id", "version"),)
    dataset_id: UUID = Field(foreign_key="datasets.id", ondelete="CASCADE", index=True)
    version: int
    created_by: UUID = Field(foreign_key="users.id")
    created_at: datetime = timestamp_now()
    columns: dict = Field(sa_type=JSONB)
    records: list = Field(sa_type=JSONB)
