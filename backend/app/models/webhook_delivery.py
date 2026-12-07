from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel

from .timestamps import timestamp_now


class WebhookDelivery(SQLModel, table=True):
    __tablename__ = "webhook_deliveries"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    webhook_id: UUID = Field(foreign_key="webhooks.id", ondelete="CASCADE", index=True)
    event_id: UUID = Field(foreign_key="outbox_events.id", ondelete="CASCADE")
    status: str = Field(default="pending", index=True)
    attempts: int = 0
    next_attempt: datetime = timestamp_now()
    http_status: int | None = None
    __table_args__ = (UniqueConstraint("event_id", "webhook_id"),)
