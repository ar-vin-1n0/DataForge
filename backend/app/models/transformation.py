from uuid import UUID, uuid4

from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel


class Transformation(SQLModel, table=True):
    __tablename__ = "transformations"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    dataset_id: UUID = Field(foreign_key="datasets.id", ondelete="CASCADE", index=True)
    output_dataset_id: UUID = Field(foreign_key="datasets.id", ondelete="CASCADE")
    configuration: dict = Field(sa_type=JSONB)
