from datetime import UTC, datetime

from sqlalchemy import DateTime, FetchedValue, func
from sqlmodel import Field


def timestamp_now():
    return Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),
        sa_column_kwargs={"server_default": func.now()},
    )


def timestamp_updated():
    """PostgreSQL's BEFORE UPDATE trigger supplies the value for every writer."""
    return Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),
        sa_column_kwargs={"server_default": func.now(), "server_onupdate": FetchedValue()},
    )
