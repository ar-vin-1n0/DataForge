from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.dataset import Name
from app.schemas.record import RecordResponse

Scope = Literal["records:read", "exports:read"]
Format = Literal["csv", "xlsx", "json"]


class KeyCreate(BaseModel):
    name: Name
    scopes: set[Scope] = Field(min_length=1)
    lifetime_days: int = Field(default=90, ge=1, le=365)


class KeyInfo(BaseModel):
    id: UUID
    name: str
    dataset_id: UUID
    scopes: list[Scope]
    expires_at: datetime
    revoked: bool


class KeyIssued(KeyInfo):
    key: str


class ReviewInfo(BaseModel):
    id: UUID
    dataset_id: UUID
    requested_by: UUID
    reviewed_by: UUID | None
    status: str
    created_at: datetime
    version: int | None
    comment: str | None


class ReviewDetail(ReviewInfo):
    columns: dict
    records: list[RecordResponse]


class Decision(BaseModel):
    decision: Literal["approve", "reject"]
    comment: str | None = Field(default=None, max_length=2000)


class Subscription(BaseModel):
    destination: Name


class HookInfo(Subscription):
    id: UUID
    dataset_id: UUID
    enabled: bool


class DeliveryInfo(BaseModel):
    webhook_id: UUID
    id: UUID
    event_id: UUID
    attempts: int
    status: str
    http_status: int | None
    next_attempt: datetime


class PublishedPage(BaseModel):
    dataset_id: UUID
    version: int
    columns: dict
    records: list[RecordResponse]
    offset: int
    limit: int
