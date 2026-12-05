from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlmodel import Field, Relationship, SQLModel  # pyright: ignore[reportMissingImports]

from .enums import OrganizationRole, database_enum
from .timestamps import timestamp_now, timestamp_updated

if TYPE_CHECKING:
    from .organization import Organization
    from .user import User


class OrganizationMember(SQLModel, table=True):
    __mapper_args__ = {"eager_defaults": True}
    __tablename__ = "organization_members"

    organization_id: UUID = Field(
        foreign_key="organizations.id", primary_key=True, ondelete="CASCADE"
    )
    user_id: UUID = Field(foreign_key="users.id", primary_key=True, index=True, ondelete="CASCADE")
    role: OrganizationRole = Field(
        default=OrganizationRole.MEMBER,
        sa_type=database_enum(OrganizationRole, "organization_role"),
        sa_column_kwargs={"server_default": "member"},
    )
    joined_at: datetime = timestamp_now()
    updated_at: datetime = timestamp_updated()

    organization: "Organization" = Relationship(back_populates="memberships")
    user: "User" = Relationship(back_populates="organization_memberships")
