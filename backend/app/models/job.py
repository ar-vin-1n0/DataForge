from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from .timestamps import timestamp_now


class Job(SQLModel, table=True):
    __tablename__ = "jobs"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    workspace_id: UUID = Field(foreign_key="workspaces.id", ondelete="CASCADE", index=True)
    created_by: UUID = Field(foreign_key="users.id")
    kind: str
    status: str = Field(default="queued", index=True)
    progress: int = 0
    attempt: int = 0
    payload: dict = Field(sa_type=JSONB)
    content: bytes | None = Field(default=None)
    result_id: UUID | None = None
    created_at: datetime = timestamp_now()
