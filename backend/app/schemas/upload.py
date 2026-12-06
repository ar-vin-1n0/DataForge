from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class ConnectorImport(BaseModel):
    connector: str = Field(min_length=1, max_length=100)


class UploadResponse(BaseModel):
    id: UUID
    dataset_id: UUID
    filename: str
    source: str
    row_count: int
    created_by: UUID
    created_at: datetime
