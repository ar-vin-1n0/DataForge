from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.dataset import Name
from app.schemas.transformation import TransformRequest
from app.services.dependencies import execution_order

Key = Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,47}$")]


class Op(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DatasetInput(Op):
    kind: Literal["dataset"]
    dataset_id: UUID


class ConnectorInput(Op):
    kind: Literal["connector"]
    connector_id: UUID


class Validation(Op):
    kind: Literal["validate"]
    source: Key
    stop_on_invalid: bool = True


class Transform(Op):
    kind: Literal["transform"]
    source: Key
    pipeline: TransformRequest


class Review(Op):
    kind: Literal["review"]
    source: Key


class Position(Op):
    x: float = Field(ge=-1000000, le=1000000)
    y: float = Field(ge=-1000000, le=1000000)


class Node(Op):
    position: Position | None = None
    key: Key
    requires: list[Key] = Field(default_factory=list, max_length=32)
    operation: Annotated[
        DatasetInput | ConnectorInput | Validation | Transform | Review, Field(discriminator="kind")
    ]


class Definition(Op):
    name: Name
    max_attempts: int = Field(default=3, ge=1, le=5)
    steps: list[Node] = Field(min_length=1, max_length=32)

    @model_validator(mode="after")
    def valid_graph(self):
        execution_order(self.steps)
        return self


class Weekly(Op):
    weekday: int = Field(ge=0, le=6)
    hour: int = Field(ge=0, le=23)
    minute: int = Field(default=0, ge=0, le=59)


class PipelineInfo(BaseModel):
    id: UUID
    name: str
    max_attempts: int


class PipelineDetail(Definition):
    id: UUID


class RunInfo(BaseModel):
    id: UUID
    job_id: UUID
    status: str
    attempt: int
    trigger: str
    created_at: datetime
    outputs: dict


class RunDetail(RunInfo):
    affected_dataset_id: UUID | None
    pipeline_id: UUID
    definition: Definition
    attention_step: str | None
    error: str | None


class ScheduleInfo(Weekly):
    due_at: datetime
