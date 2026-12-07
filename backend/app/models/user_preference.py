from uuid import UUID

from sqlmodel import Field, SQLModel


class UserPreference(SQLModel, table=True):
    __tablename__ = "user_preferences"
    user_id: UUID = Field(primary_key=True, foreign_key="users.id", ondelete="CASCADE")
    mode: str = Field(default="personal")
    theme: str = Field(default="light")
    density: str = Field(default="comfortable")
    interface: str = Field(default="basic")
    initial_workspace_id: UUID | None = Field(
        default=None, foreign_key="workspaces.id", ondelete="SET NULL"
    )
