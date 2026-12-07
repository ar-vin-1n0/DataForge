from uuid import UUID

from sqlmodel import Field, SQLModel


class Favorite(SQLModel, table=True):
    __tablename__ = "favorites"
    user_id: UUID = Field(foreign_key="users.id", ondelete="CASCADE", primary_key=True)
    dataset_id: UUID = Field(foreign_key="datasets.id", ondelete="CASCADE", primary_key=True)
