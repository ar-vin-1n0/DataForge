from datetime import datetime
from uuid import UUID, uuid4

from sqlmodel import Field, SQLModel

from .timestamps import timestamp_now


class JobLog(SQLModel, table=True):
    __tablename__ = "job_logs"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    job_id: UUID = Field(foreign_key="jobs.id", ondelete="CASCADE", index=True)
    attempt: int
    message: str
    created_at: datetime = timestamp_now()
