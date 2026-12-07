from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from .timestamps import timestamp_now


class OutboxEvent(SQLModel, table=True):
    __tablename__ = "outbox_events"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    version_id: UUID = Field(foreign_key="dataset_snapshots.id", ondelete="CASCADE", unique=True)
    payload: dict = Field(sa_type=JSONB)
    created_at: datetime = timestamp_now()
