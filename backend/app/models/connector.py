from uuid import UUID, uuid4

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class Connector(SQLModel, table=True):
    __tablename__ = "connectors"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    __table_args__ = (UniqueConstraint("workspace_id", "name"),)
    workspace_id: UUID = Field(foreign_key="workspaces.id", ondelete="CASCADE", index=True)
    name: str
    source: str
