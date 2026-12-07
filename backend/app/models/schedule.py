from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime
from sqlmodel import Field, SQLModel


class Schedule(SQLModel, table=True):
    __tablename__ = "pipeline_schedules"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    pipeline_id: UUID = Field(foreign_key="pipelines.id", ondelete="CASCADE", unique=True)
    actor_id: UUID = Field(foreign_key="users.id")
    weekday: int
    hour: int
    minute: int
    due_at: datetime = Field(sa_type=DateTime(timezone=True), index=True)
