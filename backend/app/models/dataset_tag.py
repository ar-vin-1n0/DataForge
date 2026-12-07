from uuid import UUID

from sqlmodel import Field, SQLModel


class DatasetTag(SQLModel, table=True):
    __tablename__ = "dataset_tags"
    dataset_id: UUID = Field(foreign_key="datasets.id", ondelete="CASCADE", primary_key=True)
    name: str = Field(primary_key=True, max_length=40)
