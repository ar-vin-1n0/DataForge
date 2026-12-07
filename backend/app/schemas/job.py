from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.schemas.dataset import Name
from app.schemas.transformation import TransformRequest


class ValidationJob(BaseModel):
    dataset_id: UUID


class TransformJob(ValidationJob):
    pipeline: TransformRequest


class ConnectorJob(BaseModel):
    connector_id: UUID


class JobResponse(BaseModel):
    id: UUID
    workspace_id: UUID
    created_by: UUID
    kind: str
    status: Literal["queued", "running", "succeeded", "failed", "cancelled"]
    progress: int
    attempt: int
    created_at: datetime
    result_id: UUID | None


class LogResponse(BaseModel):
    attempt: int
    message: str
    created_at: datetime


class ConnectorConfig(BaseModel):
    name: Name
    source: Name


class ConnectorResponse(ConnectorConfig):
    id: UUID
    workspace_id: UUID
