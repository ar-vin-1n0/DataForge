from uuid import UUID, uuid4

from sqlmodel import Field, SQLModel


class SavedView(SQLModel, table=True):
    __tablename__ = "saved_views"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    dataset_id: UUID = Field(foreign_key="datasets.id", ondelete="CASCADE", index=True)
    user_id: UUID = Field(foreign_key="users.id", ondelete="CASCADE", index=True)
    name: str = Field(max_length=100)
    query: str
    sort: str
    descending: bool
