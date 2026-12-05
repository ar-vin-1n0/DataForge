from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.models.enums import OrganizationRole

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]


class ResourceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name
    slug: Annotated[str, Field(min_length=1, max_length=150, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")]
    description: str | None = None


class ResourceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name | None = None
    description: str | None = None

    @model_validator(mode="after")
    def check_patch(self):
        if not self.model_fields_set or ("name" in self.model_fields_set and self.name is None):
            raise ValueError("Supply a name or description; name cannot be null")
        return self


class OrganizationCreate(ResourceCreate):
    pass


class OrganizationUpdate(ResourceUpdate):
    pass


class OrganizationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    slug: str
    description: str | None
    is_active: bool


class OrganizationRoleUpdate(BaseModel):
    role: OrganizationRole


class OrganizationMemberCreate(OrganizationRoleUpdate):
    user_id: UUID


class OrganizationMemberResponse(OrganizationMemberCreate):
    model_config = ConfigDict(from_attributes=True)
    organization_id: UUID


class OwnershipTransfer(BaseModel):
    successor_id: UUID
