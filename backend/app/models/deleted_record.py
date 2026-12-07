from datetime import datetime
from uuid import UUID

from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from .timestamps import timestamp_now


class DeletedRecord(SQLModel, table=True):
    __tablename__ = "deleted_records"
    id: UUID = Field(primary_key=True)
    dataset_id: UUID = Field(foreign_key="datasets.id", ondelete="CASCADE", index=True)
    data: dict = Field(sa_type=JSONB)
    deleted_at: datetime = timestamp_now()
