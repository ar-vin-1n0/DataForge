from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, StringConstraints

Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=150, pattern=r"^[^\x00]+$"),
]
Kind = Literal["text", "integer", "number", "boolean", "json"]


class DatasetCreate(BaseModel):
    name: Name


class DatasetRename(DatasetCreate):
    expected_name: Name


class DatasetResponse(DatasetCreate):
    id: UUID
    workspace_id: UUID
    created_at: datetime


class ColumnCreate(BaseModel):
    name: Name
    kind: Kind


class ColumnResponse(ColumnCreate):
    is_identifier: bool = False
    id: UUID
