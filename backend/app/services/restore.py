from uuid import UUID

from sqlalchemy import delete, func

from app.models import ChangeHistory, DatasetColumn, DraftRecord, ValidationRule
from app.services.versions import get


async def restore(db, dataset_id, number):
    version = await get(db, dataset_id, number)
    await db.execute(delete(DraftRecord).where(DraftRecord.dataset_id == dataset_id))
    await db.execute(delete(DatasetColumn).where(DatasetColumn.dataset_id == dataset_id))
    await db.execute(
        delete(ValidationRule).where(
            ValidationRule.dataset_id == dataset_id,
            ValidationRule.definition["column"].astext.not_in(list(version.columns)),
        )
    )
    db.add_all(
        DatasetColumn(dataset_id=dataset_id, name=k, kind=v) for k, v in version.columns.items()
    )
    db.add_all(
        DraftRecord(dataset_id=dataset_id, id=UUID(r["id"]), data=r["data"])
        for r in version.records
    )
    db.add(
        ChangeHistory(
            dataset_id=dataset_id,
            transaction_id=await db.scalar(func.txid_current()),
            action=f"restore.v{number}",
        )
    )
    await db.commit()
