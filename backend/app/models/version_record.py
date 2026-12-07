from uuid import UUID, uuid4

from sqlalchemy import UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel


class VersionRecord(SQLModel, table=True):
    __tablename__ = "version_records"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    version_id: UUID = Field(foreign_key="dataset_snapshots.id", ondelete="CASCADE", index=True)
    record_id: UUID
    data: dict = Field(sa_type=JSONB)
    __table_args__ = (UniqueConstraint("version_id", "record_id"),)
