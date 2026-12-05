from datetime import datetime
from typing import TYPE_CHECKING, Optional
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKeyConstraint, UniqueConstraint
from sqlmodel import Field, Relationship, SQLModel

from .timestamps import timestamp_now

if TYPE_CHECKING:
    from .session import AuthSession
    from .user import User


class RefreshToken(SQLModel, table=True):
    __tablename__ = "refresh_tokens"
    __table_args__ = (
        ForeignKeyConstraint(
            ["family_id", "user_id"],
            ["sessions.id", "sessions.user_id"],
            name="fk_refresh_session_owner",
            ondelete="CASCADE",
        ),
        UniqueConstraint("id", "user_id", "family_id", name="uq_refresh_token_id_user_family"),
        ForeignKeyConstraint(
            ["replaced_by_id", "user_id", "family_id"],
            ["refresh_tokens.id", "refresh_tokens.user_id", "refresh_tokens.family_id"],
            name="fk_refresh_token_family_replacement",
        ),
        CheckConstraint("expires_at <= family_expires_at", name="ck_refresh_family_expiry"),
        CheckConstraint("replaced_by_id <> id", name="ck_refresh_token_not_self"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(foreign_key="users.id", index=True, ondelete="CASCADE")
    token_hash: str = Field(unique=True, index=True, repr=False)
    family_id: UUID = Field(index=True)
    expires_at: datetime = Field(sa_type=DateTime(timezone=True))
    family_expires_at: datetime = Field(sa_type=DateTime(timezone=True))
    used_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    revoked_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    replaced_by_id: UUID | None = Field(default=None, unique=True)
    created_at: datetime = timestamp_now()

    user: "User" = Relationship(back_populates="refresh_tokens")
    auth_session: "AuthSession" = Relationship(
        back_populates="refresh_tokens",
        sa_relationship_kwargs={"foreign_keys": "RefreshToken.family_id"},
    )
    replacement: Optional["RefreshToken"] = Relationship(
        back_populates="predecessor",
        sa_relationship_kwargs={
            "remote_side": "RefreshToken.id",
            "foreign_keys": "RefreshToken.replaced_by_id",
        },
    )
    predecessor: Optional["RefreshToken"] = Relationship(
        back_populates="replacement",
        sa_relationship_kwargs={"foreign_keys": "RefreshToken.replaced_by_id"},
    )
