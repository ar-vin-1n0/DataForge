from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.schemas.validation import SnapshotResponse, SnapshotSummary

VersionSummary = SnapshotSummary
VersionResponse = SnapshotResponse


class DatasetState(BaseModel):
    state: Literal["draft", "published"]
    latest_version: int | None


class VersionDiff(BaseModel):
    added: list[UUID]
    removed: list[UUID]
    modified: list[UUID]
    columns: dict


class LineageEdge(BaseModel):
    dataset_id: UUID
    source_id: UUID
    operation: str
    transformation_id: UUID


class Change(BaseModel):
    id: UUID
    action: str
    created_at: datetime
    transaction_id: int
