import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlmodel import select

from app.models import ApiKey, Dataset, Organization, Workspace
from app.schemas.publication import KeyInfo, KeyIssued


async def issue(db, dataset_id, actor, data):
    secret = "df_" + secrets.token_urlsafe(32)
    key = ApiKey(
        dataset_id=dataset_id,
        name=data.name,
        scopes=sorted(data.scopes),
        created_by=actor,
        digest=hashlib.sha256(secret.encode()).hexdigest(),
        expires_at=datetime.now(UTC) + timedelta(days=data.lifetime_days),
    )
    db.add(key)
    await db.commit()
    return KeyIssued(**KeyInfo.model_validate(key, from_attributes=True).model_dump(), key=secret)


async def authorize(db, dataset_id, raw, scope):
    if not raw or len(raw) > 128:
        raise HTTPException(401, "Invalid API key")
    key = await db.scalar(
        select(ApiKey)
        .join(Dataset, Dataset.id == ApiKey.dataset_id)
        .join(Workspace, Workspace.id == Dataset.workspace_id)
        .join(Organization, Organization.id == Workspace.organization_id)
        .where(
            ApiKey.dataset_id == dataset_id,
            ApiKey.digest == hashlib.sha256(raw.encode()).hexdigest(),
            ~ApiKey.revoked,
            ApiKey.expires_at > datetime.now(UTC),
            Organization.is_active,
        )
    )
    if key is None:
        raise HTTPException(401, "Invalid API key")
    if scope not in key.scopes:
        raise HTTPException(403, "API key scope required")
