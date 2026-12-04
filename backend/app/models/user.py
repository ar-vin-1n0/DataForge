from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlmodel import Field, Relationship, SQLModel

from .organization_member import OrganizationMember
from .workspace_member import WorkspaceMember

if TYPE_CHECKING:
    from .invitation import Invitation
    from .organization import Organization
    from .refresh_token import RefreshToken
    from .workspace import Workspace


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    username: str = Field(max_length=100, unique=True)
    email: str = Field(max_length=255, unique=True, index=True)
    hashed_password: str = Field(repr=False)
    full_name: str | None = Field(default=None, max_length=150)
    is_active: bool = Field(default=True)
    is_verified: bool = Field(default=False)

    organization_memberships: list[OrganizationMember] = Relationship(
        back_populates="user", cascade_delete=True, passive_deletes=True
    )
    workspace_memberships: list[WorkspaceMember] = Relationship(
        back_populates="user", cascade_delete=True, passive_deletes=True
    )
    organizations: list["Organization"] = Relationship(
        back_populates="members",
        link_model=OrganizationMember,
        sa_relationship_kwargs={"viewonly": True},
    )
    workspaces: list["Workspace"] = Relationship(
        back_populates="members",
        link_model=WorkspaceMember,
        sa_relationship_kwargs={"viewonly": True},
    )
    created_organizations: list["Organization"] = Relationship(
        back_populates="creator", passive_deletes="all"
    )
    created_workspaces: list["Workspace"] = Relationship(
        back_populates="creator", passive_deletes="all"
    )
    refresh_tokens: list["RefreshToken"] = Relationship(
        back_populates="user", cascade_delete=True, passive_deletes=True
    )
    sent_invitations: list["Invitation"] = Relationship(
        back_populates="inviter", passive_deletes="all"
    )
