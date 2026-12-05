from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.enums import WorkspaceRole
from app.schemas.organization import ResourceCreate, ResourceUpdate


class WorkspaceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    organization_id: UUID
    name: str
    slug: str
    is_archived: bool
    description: str | None


class GrantMember(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: UUID
    role: WorkspaceRole


class MemberResponse(GrantMember):
    model_config = ConfigDict(from_attributes=True)
    workspace_id: UUID


class WorkspaceCreate(ResourceCreate):
    pass


class WorkspaceUpdate(ResourceUpdate):
    pass


class WorkspaceRoleUpdate(BaseModel):
    role: WorkspaceRole


class RecoverAdmin(BaseModel):
    user_id: UUID
