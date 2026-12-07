from datetime import datetime
from uuid import UUID, uuid4

from sqlmodel import Field, SQLModel

from .timestamps import timestamp_now


class Notification(SQLModel, table=True):
    __tablename__ = "notifications"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    workspace_id: UUID = Field(foreign_key="workspaces.id", ondelete="CASCADE", index=True)
    user_id: UUID = Field(foreign_key="users.id", ondelete="CASCADE", index=True)
    kind: str
    message: str
    resource_id: UUID
    is_read: bool = False
    created_at: datetime = timestamp_now()
