from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, JsonValue


class RecordWrite(BaseModel):
    data: dict[str, JsonValue]


class RecordResponse(RecordWrite):
    id: UUID


class RecordEdit(RecordWrite):
    expected: dict[str, JsonValue] | None = None


class ConditionalChange(BaseModel):
    id: UUID
    expected: dict[str, JsonValue]


class BatchChange(BaseModel):
    action: Literal["edit", "delete"]
    records: list[ConditionalChange] = Field(min_length=1, max_length=100)
    data: dict[str, JsonValue] | None = None
