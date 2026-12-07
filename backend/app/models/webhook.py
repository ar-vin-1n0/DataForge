from uuid import UUID, uuid4

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class Webhook(SQLModel, table=True):
    __tablename__ = "webhooks"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    dataset_id: UUID = Field(foreign_key="datasets.id", ondelete="CASCADE", index=True)
    destination: str
    enabled: bool = True
    __table_args__ = (UniqueConstraint("dataset_id", "destination"),)
