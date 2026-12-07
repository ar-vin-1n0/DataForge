from datetime import datetime
from uuid import UUID, uuid4

from sqlmodel import Field, SQLModel

from .timestamps import timestamp_now


class ReviewComment(SQLModel, table=True):
    __tablename__ = "review_comments"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    review_id: UUID = Field(foreign_key="approvals.id", ondelete="CASCADE", index=True)
    author_id: UUID = Field(foreign_key="users.id", ondelete="CASCADE")
    body: str = Field(max_length=2000)
    created_at: datetime = timestamp_now()
