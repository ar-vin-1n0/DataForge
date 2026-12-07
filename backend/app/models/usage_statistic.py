from uuid import UUID

from sqlalchemy import BigInteger
from sqlmodel import Field, SQLModel


class UsageStatistic(SQLModel, table=True):
    __tablename__ = "usage_statistics"
    workspace_id: UUID = Field(foreign_key="workspaces.id", ondelete="CASCADE", primary_key=True)
    metric: str = Field(primary_key=True)
    count: int = Field(sa_type=BigInteger)
