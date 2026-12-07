from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, literal, union_all
from sqlmodel import select

from app.api.dependencies import DB, Current, workspace_access
from app.core.permissions import (
    OrganizationPermission,
    Permission,
    has_workspace_permission,
    permitted_organization_ids,
    permitted_workspace_ids,
)
from app.models import (
    Dataset,
    DatasetColumn,
    DraftRecord,
    Job,
    Pipeline,
    UserPreference,
)
from app.schemas.organization import Name
from app.services import datasets, organizations, workspaces
from app.services.tenant_access import lock_users

router = APIRouter(tags=["studio"])
reader = Depends(workspace_access(Permission.WORKSPACE_VIEW))


class Preferences(BaseModel):
    theme: Literal["light", "dark"] = "light"
    mode: Literal["personal", "business"] = "personal"
    density: Literal["comfortable", "compact"] = "comfortable"
    interface: Literal["basic", "advanced"] = "basic"


class Onboarding(BaseModel):
    mode: Literal["personal", "business"]
    organization: Name = "Personal organization"
    workspace: Name = "My workspace"


@router.get("/users/me/preferences", response_model=Preferences)
async def get_preferences(db: DB, current: Current):
    return await db.get(UserPreference, current.user.id) or Preferences()


async def locked_preference(db, uid):
    await lock_users(db, uid)
    row = await db.get(UserPreference, uid)
    if row is None:
        row = UserPreference(user_id=uid)
        db.add(row)
    return row


@router.put("/users/me/preferences", response_model=Preferences)
async def save_preferences(data: Preferences, db: DB, current: Current):
    row = await locked_preference(db, current.user.id)
    for key, value in data.model_dump().items():
        setattr(row, key, value)
    await db.commit()
    return row


@router.post("/users/me/onboarding")
async def onboard(data: Onboarding, db: DB, current: Current) -> dict[str, UUID]:
    uid = current.user.id
    row = await locked_preference(db, uid)
    if row.initial_workspace_id:
        if not await has_workspace_permission(
            db, uid, row.initial_workspace_id, Permission.WORKSPACE_VIEW
        ):
            raise HTTPException(409, "Initial workspace is no longer accessible")
        return {"workspace_id": row.initial_workspace_id}
    org = await organizations.create_organization(db, uid, data.organization, f"studio-{uid.hex}")
    ws = await workspaces.create_workspace(db, uid, org.id, data.workspace, "main")
    row.mode, row.initial_workspace_id = data.mode, ws.id
    await db.commit()
    return {"workspace_id": ws.id}


@router.get("/workspaces/{workspace_id}/permissions")
async def permissions(workspace_id: UUID, db: DB, current=reader) -> list[Permission]:
    stmt = union_all(
        *(
            select(literal(p.value)).where(
                literal(workspace_id).in_(permitted_workspace_ids(current.user.id, p))
            )
            for p in Permission
        )
    )
    return (await db.scalars(stmt)).all()


@router.get("/organizations/{organization_id}/permissions")
async def organization_permissions(
    organization_id: UUID, db: DB, current: Current
) -> list[OrganizationPermission]:
    stmt = union_all(
        *(
            select(literal(p.value)).where(
                literal(organization_id).in_(permitted_organization_ids(current.user.id, p))
            )
            for p in OrganizationPermission
        )
    )
    grants = (await db.scalars(stmt)).all()
    if not grants:
        raise HTTPException(403, "Organization permission required")
    return grants


@router.get("/workspaces/{workspace_id}/overview")
async def overview(workspace_id: UUID, db: DB, current=reader) -> dict[str, int]:
    result = {}
    for key, model in (("datasets", Dataset), ("pipelines", Pipeline), ("jobs", Job)):
        result[key] = await db.scalar(
            select(func.count()).select_from(model).where(model.workspace_id == workspace_id)
        )
    return result


@router.get("/workspaces/{workspace_id}/search")
async def search(
    workspace_id: UUID, db: DB, q: str = Query(min_length=1, max_length=100), current=reader
):
    matches = []
    for kind, model in (("dataset", Dataset), ("pipeline", Pipeline)):
        rows = await db.execute(
            select(model.id, model.name)
            .where(model.workspace_id == workspace_id, model.name.icontains(q, autoescape=True))
            .order_by(model.name, model.id)
            .limit(25)
        )
        matches.extend({"kind": kind, "id": id, "name": name} for id, name in rows)
    return matches


@router.get("/workspaces/{workspace_id}/datasets/{dataset_id}/statistics")
async def dataset_statistics(
    workspace_id: UUID, dataset_id: UUID, db: DB, current=reader
) -> dict[str, int]:
    await datasets.get(db, workspace_id, dataset_id)
    return {
        key: await db.scalar(
            select(func.count()).select_from(model).where(model.dataset_id == dataset_id)
        )
        for key, model in (("records", DraftRecord), ("columns", DatasetColumn))
    }
