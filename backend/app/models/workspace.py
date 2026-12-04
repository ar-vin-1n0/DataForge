from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, Relationship, SQLModel

from .timestamps import timestamp_now, timestamp_updated
from .workspace_member import WorkspaceMember

if TYPE_CHECKING:
    from .invitation import Invitation
    from .organization import Organization
    from .user import User


class Workspace(SQLModel, table=True):
    __mapper_args__ = {"eager_defaults": True}
    __tablename__ = "workspaces"
    __table_args__ = (
        UniqueConstraint("organization_id", "slug", name="uq_workspace_org_slug"),
        UniqueConstraint("id", "organization_id", name="uq_workspace_id_org"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    organization_id: UUID = Field(foreign_key="organizations.id", index=True, ondelete="CASCADE")
    name: str = Field(max_length=150)
    slug: str = Field(max_length=150)
    description: str | None = None
    created_by: UUID = Field(foreign_key="users.id", ondelete="RESTRICT")
    is_archived: bool = Field(default=False)
    created_at: datetime = timestamp_now()
    updated_at: datetime = timestamp_updated()

    organization: "Organization" = Relationship(back_populates="workspaces")
    creator: "User" = Relationship(back_populates="created_workspaces")
    memberships: list[WorkspaceMember] = Relationship(
        back_populates="workspace", cascade_delete=True, passive_deletes=True
    )
    members: list["User"] = Relationship(
        back_populates="workspaces",
        link_model=WorkspaceMember,
        sa_relationship_kwargs={"viewonly": True},
    )
    invitations: list["Invitation"] = Relationship(
        back_populates="workspace",
        cascade_delete=True,
        passive_deletes=True,
        sa_relationship_kwargs={"foreign_keys": "Invitation.workspace_id"},
    )
