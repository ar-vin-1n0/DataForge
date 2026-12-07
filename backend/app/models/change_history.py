from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, UniqueConstraint
from sqlmodel import Field, SQLModel

from .timestamps import timestamp_now


class ChangeHistory(SQLModel, table=True):
    __tablename__ = "change_history"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    dataset_id: UUID = Field(foreign_key="datasets.id", ondelete="CASCADE", index=True)
    transaction_id: int = Field(sa_type=BigInteger)
    action: str
    created_at: datetime = timestamp_now()
    __table_args__ = (UniqueConstraint("dataset_id", "transaction_id", "action"),)
