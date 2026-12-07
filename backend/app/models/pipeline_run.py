from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from .timestamps import timestamp_now


class PipelineRun(SQLModel, table=True):
    __tablename__ = "pipeline_runs"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    pipeline_id: UUID = Field(foreign_key="pipelines.id", ondelete="CASCADE", index=True)
    job_id: UUID = Field(foreign_key="jobs.id", ondelete="CASCADE", unique=True)
    trigger: str
    outputs: dict = Field(default_factory=dict, sa_type=JSONB)
    created_at: datetime = timestamp_now()
