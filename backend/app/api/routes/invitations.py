from uuid import UUID

from fastapi import APIRouter

from app.api.dependencies import DB, Current, Page
from app.models.enums import InvitationStatus
from app.schemas.invitation import (
    InvitationAccept,
    InvitationCreate,
    InvitationCreatedResponse,
    InvitationResponse,
)
from app.services import invitations
from app.services.notifications import notification

router = APIRouter(tags=["invitations"])


@router.post("/invitations", response_model=InvitationCreatedResponse, status_code=201)
async def create(data: InvitationCreate, current: Current, db: DB):
    invitation, token = await invitations.create_invitation(
        db, current.user.id, **data.model_dump()
    )
    await notification.invitation(
        invitation.email, "workspace" if invitation.workspace_id else "organization", token
    )
    await db.commit()
    return invitation


@router.post("/invitations/accept", response_model=InvitationResponse)
async def accept(data: InvitationAccept, current: Current, db: DB):
    result = await invitations.accept_invitation(db, current.user.id, data.token.get_secret_value())
    await db.commit()
    return result


@router.get("/organizations/{organization_id}/invitations", response_model=list[InvitationResponse])
async def list_organization_invitations(
    organization_id: UUID,
    current: Current,
    db: DB,
    page: Page,
    status: InvitationStatus | None = None,
):
    return await invitations.list_organization_invitations(
        db, current.user.id, organization_id, page.limit, page.offset, status
    )


@router.get("/workspaces/{workspace_id}/invitations", response_model=list[InvitationResponse])
async def list_workspace_invitations(
    workspace_id: UUID, current: Current, db: DB, page: Page, status: InvitationStatus | None = None
):
    return await invitations.list_workspace_invitations(
        db, current.user.id, workspace_id, page.limit, page.offset, status
    )


@router.delete("/invitations/{invitation_id}", status_code=204)
async def revoke(invitation_id: UUID, current: Current, db: DB):
    await invitations.revoke_invitation(db, current.user.id, invitation_id)
    await db.commit()
