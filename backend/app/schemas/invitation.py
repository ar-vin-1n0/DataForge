from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr

from app.models.enums import InvitationStatus, OrganizationRole, WorkspaceRole


class InvitationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: UUID
    email: EmailStr = Field(max_length=255)
    workspace_id: UUID | None = None
    workspace_role: WorkspaceRole | None = None
    organization_role: OrganizationRole | None = None


class InvitationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    organization_id: UUID
    email: str
    workspace_id: UUID | None
    workspace_role: WorkspaceRole | None
    organization_role: OrganizationRole | None
    status: InvitationStatus
    is_expired: bool
    expires_at: datetime
    accepted_at: datetime | None


class InvitationCreatedResponse(InvitationResponse):
    pass


class InvitationAccept(BaseModel):
    token: SecretStr = Field(min_length=1, max_length=128)
