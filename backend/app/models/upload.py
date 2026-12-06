from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Column, LargeBinary
from sqlmodel import Field, SQLModel

from .timestamps import timestamp_now


class Upload(SQLModel, table=True):
    __tablename__ = "uploads"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    dataset_id: UUID = Field(foreign_key="datasets.id", ondelete="CASCADE", index=True)
    created_by: UUID = Field(foreign_key="users.id")
    filename: str = Field(max_length=255)
    source: str = Field(max_length=16)
    row_count: int
    created_at: datetime = timestamp_now()
    content: bytes = Field(repr=False, sa_column=Column(LargeBinary, nullable=False))
