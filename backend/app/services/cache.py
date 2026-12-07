import json

from fastapi import HTTPException
from redis.exceptions import RedisError
from sqlalchemy.orm import defer
from sqlmodel import select

from app.models import DatasetSnapshot, VersionRecord


async def published(db, dataset_id, number=None, metadata_only=False):
    query = select(DatasetSnapshot).where(DatasetSnapshot.dataset_id == dataset_id)
    if number is not None:
        query = query.where(DatasetSnapshot.version == number)
    if metadata_only:
        query = query.options(defer(DatasetSnapshot.records))
    version = await db.scalar(query.order_by(DatasetSnapshot.version.desc()).limit(1))
    if version is None:
        raise HTTPException(404, "Published version not found")
    return version


async def page(db, cache, dataset_id, number, limit, offset):
    version = await published(db, dataset_id, number, metadata_only=True)
    key = f"dataforge:published:{version.id}:{limit}:{offset}"
    try:
        cached = await cache.get(key)
        if cached:
            return json.loads(cached)
    except (RedisError, ValueError):
        pass
    rows = await db.scalars(
        select(VersionRecord)
        .where(VersionRecord.version_id == version.id)
        .order_by(VersionRecord.record_id)
        .limit(limit)
        .offset(offset)
    )
    result = {
        "dataset_id": str(dataset_id),
        "version": version.version,
        "columns": version.columns,
        "limit": limit,
        "offset": offset,
        "records": [{"id": str(r.record_id), "data": r.data} for r in rows],
    }
    encoded = json.dumps(result)
    if len(encoded) < 262144:
        try:
            await cache.set(key, encoded, ex=300)
        except RedisError:
            pass
    return result
