from uuid import UUID

from sqlalchemy import ForeignKeyConstraint
from sqlmodel import Field, SQLModel


class PipelineDependency(SQLModel, table=True):
    __tablename__ = "pipeline_dependencies"
    pipeline_id: UUID = Field(primary_key=True)
    step: str = Field(primary_key=True)
    requires: str = Field(primary_key=True)
    __table_args__ = (
        ForeignKeyConstraint(
            ["pipeline_id", "step"],
            ["pipeline_steps.pipeline_id", "pipeline_steps.key"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["pipeline_id", "requires"],
            ["pipeline_steps.pipeline_id", "pipeline_steps.key"],
            ondelete="CASCADE",
        ),
    )
