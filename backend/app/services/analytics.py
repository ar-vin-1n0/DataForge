from sqlalchemy.dialects.postgresql import insert

from app.models import UsageStatistic


async def increment(db, workspace_id, metric, amount=1):
    stmt = insert(UsageStatistic).values(workspace_id=workspace_id, metric=metric, count=amount)
    await db.execute(
        stmt.on_conflict_do_update(
            index_elements=["workspace_id", "metric"], set_={"count": UsageStatistic.count + amount}
        )
    )
