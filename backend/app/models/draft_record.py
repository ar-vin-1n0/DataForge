from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from .timestamps import timestamp_now


class DraftRecord(SQLModel, table=True):
    __tablename__ = "draft_records"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    dataset_id: UUID = Field(foreign_key="datasets.id", ondelete="CASCADE", index=True)
    data: dict = Field(sa_type=JSONB)
    created_at: datetime = timestamp_now()
