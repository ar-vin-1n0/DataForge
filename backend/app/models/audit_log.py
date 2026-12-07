from datetime import datetime
from uuid import UUID, uuid4

from sqlmodel import Field, SQLModel

from .timestamps import timestamp_now


class AuditLog(SQLModel, table=True):
    __tablename__ = "audit_logs"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    workspace_id: UUID = Field(foreign_key="workspaces.id", ondelete="CASCADE", index=True)
    actor_id: UUID | None
    action: str
    resource_id: UUID
    created_at: datetime = timestamp_now()
