from uuid import UUID

from fastapi import APIRouter

from app.api.dependencies import DB, Current, Page
from app.schemas.organization import (
    OrganizationCreate,
    OrganizationMemberCreate,
    OrganizationMemberResponse,
    OrganizationResponse,
    OrganizationRoleUpdate,
    OrganizationUpdate,
    OwnershipTransfer,
)
from app.services import memberships, organizations

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.post("", response_model=OrganizationResponse, status_code=201)
async def create(data: OrganizationCreate, current: Current, db: DB):
    result = await organizations.create_organization(db, current.user.id, **data.model_dump())
    await db.commit()
    return result


@router.get("", response_model=list[OrganizationResponse])
async def list_organizations(current: Current, db: DB, page: Page):
    return await organizations.list_organizations(db, current.user.id, page.limit, page.offset)


@router.get("/{organization_id}", response_model=OrganizationResponse)
async def get(organization_id: UUID, current: Current, db: DB):
    return await organizations.get_organization(db, current.user.id, organization_id)


@router.patch("/{organization_id}", response_model=OrganizationResponse)
async def update(organization_id: UUID, data: OrganizationUpdate, current: Current, db: DB):
    result = await organizations.update_organization(
        db, current.user.id, organization_id, **data.model_dump(exclude_unset=True)
    )
    await db.commit()
    return result


@router.post("/{organization_id}/deactivate", status_code=204)
async def deactivate(organization_id: UUID, current: Current, db: DB):
    await organizations.set_organization_active(db, current.user.id, organization_id, False)
    await db.commit()


@router.post("/{organization_id}/restore", status_code=204)
async def restore(organization_id: UUID, current: Current, db: DB):
    await organizations.set_organization_active(db, current.user.id, organization_id, True)
    await db.commit()


@router.post("/{organization_id}/transfer-ownership", status_code=204)
async def transfer(organization_id: UUID, data: OwnershipTransfer, current: Current, db: DB):
    await organizations.transfer_ownership(db, current.user.id, organization_id, data.successor_id)
    await db.commit()


@router.get("/{organization_id}/members", response_model=list[OrganizationMemberResponse])
async def members(organization_id: UUID, current: Current, db: DB, page: Page):
    return await organizations.list_organization_members(
        db, current.user.id, organization_id, page.limit, page.offset
    )


@router.post(
    "/{organization_id}/members", response_model=OrganizationMemberResponse, status_code=201
)
async def grant_member(
    organization_id: UUID, data: OrganizationMemberCreate, current: Current, db: DB
):
    result = await memberships.grant_organization_membership(
        db, current.user.id, organization_id, data.user_id, data.role
    )
    await db.commit()
    return result


@router.patch("/{organization_id}/members/{user_id}", status_code=204)
async def change_role(
    organization_id: UUID, user_id: UUID, data: OrganizationRoleUpdate, current: Current, db: DB
):
    await memberships.change_organization_membership(
        db, current.user.id, organization_id, user_id, data.role
    )
    await db.commit()


@router.delete("/{organization_id}/members/{user_id}", status_code=204)
async def remove_member(organization_id: UUID, user_id: UUID, current: Current, db: DB):
    await memberships.change_organization_membership(
        db, current.user.id, organization_id, user_id, None
    )
    await db.commit()
