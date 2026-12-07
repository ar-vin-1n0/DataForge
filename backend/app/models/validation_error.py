from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from .timestamps import timestamp_now


class QualityReport(SQLModel, table=True):
    __tablename__ = "quality_reports"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    dataset_id: UUID = Field(foreign_key="datasets.id", ondelete="CASCADE", index=True)
    total: int
    invalid: int
    counts: dict = Field(sa_type=JSONB)
    created_at: datetime = timestamp_now()


class ValidationError(SQLModel, table=True):
    __tablename__ = "validation_errors"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    report_id: UUID = Field(foreign_key="quality_reports.id", ondelete="CASCADE", index=True)
    record_id: UUID
    data: dict = Field(sa_type=JSONB)
    issues: list = Field(sa_type=JSONB)
