from uuid import UUID

from sqlmodel import Field, SQLModel


class NotificationPreference(SQLModel, table=True):
    __tablename__ = "notification_preferences"
    user_id: UUID = Field(foreign_key="users.id", ondelete="CASCADE", primary_key=True)
    category: str = Field(primary_key=True)
