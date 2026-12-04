from datetime import UTC, datetime
from typing import TYPE_CHECKING, Optional
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKeyConstraint
from sqlmodel import Field, Relationship, SQLModel

from .enums import InvitationStatus, OrganizationRole, WorkspaceRole, database_enum
from .timestamps import timestamp_now

if TYPE_CHECKING:
    from .organization import Organization
    from .user import User
    from .workspace import Workspace


class Invitation(SQLModel, table=True):
    __tablename__ = "invitations"
    __table_args__ = (
        CheckConstraint(
            "(status = 'accepted' AND accepted_at IS NOT NULL AND accepted_by IS NOT NULL) OR "
            "(status <> 'accepted' AND accepted_at IS NULL AND accepted_by IS NULL)",
            name="ck_invitation_acceptance",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "organization_id"],
            ["workspaces.id", "workspaces.organization_id"],
            name="fk_invitations_workspace",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "(workspace_id IS NULL AND organization_role IS NOT NULL AND workspace_role IS NULL) OR "
            "(workspace_id IS NOT NULL AND organization_role IS NULL AND workspace_role IS NOT NULL)",
            name="ck_invitation_target_role",
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    organization_id: UUID = Field(foreign_key="organizations.id", index=True, ondelete="CASCADE")
    workspace_id: UUID | None = Field(default=None, index=True)
    organization_role: OrganizationRole | None = Field(
        default=None, sa_type=database_enum(OrganizationRole, "organization_role")
    )
    workspace_role: WorkspaceRole | None = Field(
        default=None, sa_type=database_enum(WorkspaceRole, "workspace_role")
    )
    email: str = Field(max_length=255, index=True)
    invited_by: UUID = Field(foreign_key="users.id", ondelete="RESTRICT")
    token_hash: str = Field(unique=True, repr=False)
    status: InvitationStatus = Field(
        default=InvitationStatus.PENDING,
        sa_type=database_enum(InvitationStatus, "invitation_status"),
        sa_column_kwargs={"server_default": "pending"},
    )
    created_at: datetime = timestamp_now()
    expires_at: datetime = Field(sa_type=DateTime(timezone=True))

    accepted_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    accepted_by: UUID | None = Field(default=None, foreign_key="users.id", ondelete="RESTRICT")
    accepted_by_user: Optional["User"] = Relationship(
        sa_relationship_kwargs={"foreign_keys": "Invitation.accepted_by"}
    )
    inviter: "User" = Relationship(
        back_populates="sent_invitations",
        sa_relationship_kwargs={"foreign_keys": "Invitation.invited_by"},
    )
    organization: "Organization" = Relationship(back_populates="invitations")
    workspace: Optional["Workspace"] = Relationship(
        back_populates="invitations",
        sa_relationship_kwargs={"foreign_keys": "Invitation.workspace_id"},
    )

    @property
    def is_expired(self) -> bool:
        return self.status == InvitationStatus.PENDING and self.expires_at <= datetime.now(UTC)
