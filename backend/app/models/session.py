from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import DateTime, UniqueConstraint
from sqlmodel import Field, Relationship, SQLModel

from .timestamps import timestamp_now

if TYPE_CHECKING:
    from .refresh_token import RefreshToken
    from .user import User


class AuthSession(SQLModel, table=True):
    __tablename__ = "sessions"
    __table_args__ = (UniqueConstraint("id", "user_id", name="uq_sessions_id_user"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(foreign_key="users.id", index=True, ondelete="CASCADE")
    ip_address: str | None = Field(default=None, max_length=45)
    user_agent: str | None = Field(default=None, max_length=512)
    created_at: datetime = timestamp_now()
    last_used_at: datetime = timestamp_now()
    expires_at: datetime = Field(sa_type=DateTime(timezone=True))
    revoked_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))

    user: "User" = Relationship(back_populates="sessions")
    refresh_tokens: list["RefreshToken"] = Relationship(
        back_populates="auth_session",
        passive_deletes=True,
        cascade_delete=True,
        sa_relationship_kwargs={"foreign_keys": "RefreshToken.family_id"},
    )
