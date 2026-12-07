from uuid import UUID, uuid4

from sqlmodel import Field, SQLModel


class DatasetLineage(SQLModel, table=True):
    __tablename__ = "dataset_lineage"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    dataset_id: UUID = Field(foreign_key="datasets.id", ondelete="CASCADE", index=True)
    source_id: UUID
    operation: str
    transformation_id: UUID
