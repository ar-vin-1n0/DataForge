from uuid import UUID, uuid4

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class DatasetColumn(SQLModel, table=True):
    __tablename__ = "dataset_columns"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    __table_args__ = (UniqueConstraint("dataset_id", "name"),)
    dataset_id: UUID = Field(foreign_key="datasets.id", ondelete="CASCADE", index=True)
    name: str = Field(max_length=150)
    is_identifier: bool = Field(default=False)
    kind: str = Field(max_length=16)
