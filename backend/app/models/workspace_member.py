from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import ForeignKeyConstraint, Index
from sqlmodel import Field, Relationship, SQLModel

from .enums import WorkspaceRole, database_enum
from .timestamps import timestamp_now, timestamp_updated

if TYPE_CHECKING:
    from .user import User
    from .workspace import Workspace


class WorkspaceMember(SQLModel, table=True):
    __mapper_args__ = {"eager_defaults": True}
    __tablename__ = "workspace_members"
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "organization_id"],
            ["workspaces.id", "workspaces.organization_id"],
            name="fk_workspace_members_workspace",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "user_id"],
            ["organization_members.organization_id", "organization_members.user_id"],
            name="fk_workspace_members_organization_member",
            ondelete="CASCADE",
        ),
        Index("ix_workspace_members_org_user", "organization_id", "user_id"),
    )

    workspace_id: UUID = Field(primary_key=True)
    organization_id: UUID
    user_id: UUID = Field(foreign_key="users.id", primary_key=True, index=True, ondelete="CASCADE")
    role: WorkspaceRole = Field(
        default=WorkspaceRole.VIEWER,
        sa_type=database_enum(WorkspaceRole, "workspace_role"),
        sa_column_kwargs={"server_default": "viewer"},
    )
    joined_at: datetime = timestamp_now()
    updated_at: datetime = timestamp_updated()

    workspace: "Workspace" = Relationship(back_populates="memberships")
    user: "User" = Relationship(back_populates="workspace_memberships")
