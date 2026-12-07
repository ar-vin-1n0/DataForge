from uuid import UUID

from pydantic import BaseModel, JsonValue


class RecordWrite(BaseModel):
    data: dict[str, JsonValue]


class RecordResponse(RecordWrite):
    id: UUID
