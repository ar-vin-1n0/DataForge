from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlmodel import Field, Relationship, SQLModel

from .organization_member import OrganizationMember
from .timestamps import timestamp_now, timestamp_updated

if TYPE_CHECKING:
    from .invitation import Invitation
    from .user import User
    from .workspace import Workspace


class Organization(SQLModel, table=True):
    __mapper_args__ = {"eager_defaults": True}
    __tablename__ = "organizations"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    name: str = Field(max_length=150)
    slug: str = Field(max_length=150, unique=True, index=True)
    description: str | None = None
    created_by: UUID = Field(foreign_key="users.id", ondelete="RESTRICT")
    is_active: bool = Field(default=True)
    created_at: datetime = timestamp_now()
    updated_at: datetime = timestamp_updated()

    creator: "User" = Relationship(back_populates="created_organizations")
    memberships: list[OrganizationMember] = Relationship(
        back_populates="organization", cascade_delete=True, passive_deletes=True
    )
    members: list["User"] = Relationship(
        back_populates="organizations",
        link_model=OrganizationMember,
        sa_relationship_kwargs={"viewonly": True},
    )
    workspaces: list["Workspace"] = Relationship(
        back_populates="organization", cascade_delete=True, passive_deletes=True
    )
    invitations: list["Invitation"] = Relationship(
        back_populates="organization", cascade_delete=True, passive_deletes=True
    )
