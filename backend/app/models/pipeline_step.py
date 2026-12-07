from uuid import UUID

from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel


class PipelineStep(SQLModel, table=True):
    __tablename__ = "pipeline_steps"
    pipeline_id: UUID = Field(foreign_key="pipelines.id", ondelete="CASCADE", primary_key=True)
    key: str = Field(primary_key=True)
    operation: dict = Field(sa_type=JSONB)
    position: dict | None = Field(default=None, sa_type=JSONB)
