from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Index, text
from sqlmodel import Field, Relationship, SQLModel

from .organization_member import OrganizationMember
from .timestamps import timestamp_now, timestamp_updated
from .workspace_member import WorkspaceMember

if TYPE_CHECKING:
    from .invitation import Invitation
    from .organization import Organization
    from .refresh_token import RefreshToken
    from .session import AuthSession
    from .workspace import Workspace


class User(SQLModel, table=True):
    __mapper_args__ = {"eager_defaults": True}
    __tablename__ = "users"

    __table_args__ = (Index("uq_users_email_normalized", text("lower(btrim(email))"), unique=True),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    username: str = Field(max_length=100, unique=True)
    email: str = Field(max_length=255)
    hashed_password: str = Field(repr=False)
    full_name: str | None = Field(default=None, max_length=150)
    is_active: bool = Field(default=True)
    is_verified: bool = Field(default=False)

    email_verified_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    password_changed_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    last_login_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))

    created_at: datetime = timestamp_now()
    updated_at: datetime = timestamp_updated()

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
    sessions: list["AuthSession"] = Relationship(
        back_populates="user", cascade_delete=True, passive_deletes=True
    )
    refresh_tokens: list["RefreshToken"] = Relationship(
        back_populates="user", cascade_delete=True, passive_deletes=True
    )
    sent_invitations: list["Invitation"] = Relationship(
        back_populates="inviter",
        passive_deletes="all",
        sa_relationship_kwargs={"foreign_keys": "Invitation.invited_by"},
    )
