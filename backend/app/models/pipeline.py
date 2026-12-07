from datetime import datetime
from uuid import UUID, uuid4

from sqlmodel import Field, SQLModel

from .timestamps import timestamp_now


class Pipeline(SQLModel, table=True):
    __tablename__ = "pipelines"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    workspace_id: UUID = Field(foreign_key="workspaces.id", ondelete="CASCADE", index=True)
    name: str
    max_attempts: int = 3
    created_at: datetime = timestamp_now()
