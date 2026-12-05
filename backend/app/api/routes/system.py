from asyncpg.exceptions import PostgresError
from fastapi import APIRouter, HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.database.connection import engine

router = APIRouter(tags=["health"])


@router.get("/health", summary="Check the API process")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready", summary="Check the PostgreSQL connection")
async def ready() -> dict[str, str]:
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except (SQLAlchemyError, PostgresError, OSError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        ) from exc
    return {"status": "ready"}
