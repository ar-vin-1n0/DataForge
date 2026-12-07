from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from app.schemas.dataset import Kind, Name
from app.services.schema_detection import validate_json


class Operation(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Rename(Operation):
    op: Literal["rename"]
    column: Name
    new_name: Name


class Remove(Operation):
    op: Literal["remove"]
    column: Name


class Filter(Operation):
    op: Literal["filter"]
    column: Name
    equals: JsonValue


class Fill(Operation):
    op: Literal["fill"]
    column: Name
    value: JsonValue


class Convert(Operation):
    op: Literal["convert"]
    column: Name
    kind: Kind


class Deduplicate(Operation):
    op: Literal["deduplicate"]
    keys: list[Name] = Field(default_factory=list, max_length=256)


class Merge(Operation):
    op: Literal["merge"]
    other_dataset_id: UUID


class Join(Operation):
    op: Literal["join"]
    other_dataset_id: UUID
    left_key: Name
    right_key: Name
    mode: Literal["inner", "left"] = "inner"


class Aggregate(Operation):
    op: Literal["aggregate"]
    group_by: Name
    function: Literal["count", "sum", "mean"]
    column: Name
    output: Name


class Calculate(Operation):
    op: Literal["calculate"]
    left: Name
    right: Name
    operator: Literal["add", "subtract", "multiply", "divide"]
    output: Name


Step = Annotated[
    Rename | Remove | Filter | Fill | Convert | Deduplicate | Merge | Join | Aggregate | Calculate,
    Field(discriminator="op"),
]


class TransformRequest(BaseModel):
    name: Name
    steps: list[Step] = Field(min_length=1, max_length=32)

    @model_validator(mode="after")
    def jsonb_configuration(self):
        validate_json(self.model_dump(mode="json"))
        return self


class TransformResponse(BaseModel):
    id: UUID
    dataset_id: UUID
    output_dataset_id: UUID
    configuration: dict
