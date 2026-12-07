from datetime import datetime
from uuid import UUID

from sqlmodel import Field, SQLModel

from .timestamps import timestamp_now


class RecentResource(SQLModel, table=True):
    __tablename__ = "recent_resources"
    user_id: UUID = Field(foreign_key="users.id", ondelete="CASCADE", primary_key=True)
    dataset_id: UUID = Field(foreign_key="datasets.id", ondelete="CASCADE", primary_key=True)
    visited_at: datetime = timestamp_now()
