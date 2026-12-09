from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator

from app.schemas.dataset import Name
from app.services.schema_detection import validate_json


class ColumnRule(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    column: Name


class Required(ColumnRule):
    kind: Literal["required", "unique"]


class Bound(ColumnRule):
    kind: Literal["min", "max"]
    value: float


class Allowed(ColumnRule):
    kind: Literal["one_of"]
    values: list[JsonValue] = Field(min_length=1, max_length=100)

    @field_validator("values")
    @classmethod
    def jsonb_values(cls, values):
        validate_json(values)
        return values


Rule = Annotated[Required | Bound | Allowed, Field(discriminator="kind")]


class RuleResponse(BaseModel):
    id: UUID
    definition: Rule


class ReportResponse(BaseModel):
    id: UUID
    dataset_id: UUID
    created_at: datetime
    total: int
    invalid: int
    counts: dict[str, int]


class Issue(BaseModel):
    code: str
    column: str | None = None
    rule_id: UUID | None = None


class IssueFacet(Issue):
    rows: int


class InvalidRecord(BaseModel):
    record_id: UUID
    data: dict
    issues: list[Issue]


class SnapshotSummary(BaseModel):
    id: UUID
    version: int
    dataset_id: UUID
    created_by: UUID
    created_at: datetime


class SnapshotResponse(SnapshotSummary):
    columns: dict
    records: list[dict]
