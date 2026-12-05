import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.core.exceptions import Conflict
from app.core.permissions import (
    OrganizationPermission,
    Permission,
    permitted_organization_ids,
    permitted_workspace_ids,
)
from app.models import Invitation, User, Workspace
from app.models.enums import InvitationStatus, OrganizationRole, WorkspaceRole
from app.services.memberships import (
    ORG_ROLE_PERMISSION,
    grant_organization_membership,
    grant_workspace_membership,
)
from app.services.tenant_access import (
    lock_organization,
    lock_users,
    require_org,
    require_workspace,
)


async def _authorize(session: AsyncSession, actor_id: UUID, invitation: Invitation):
    if invitation.workspace_id is None:
        await require_org(
            session,
            actor_id,
            invitation.organization_id,
            ORG_ROLE_PERMISSION[invitation.organization_role],
        )
    else:
        workspace = await session.get(Workspace, invitation.workspace_id, populate_existing=True)
        if workspace is None or workspace.organization_id != invitation.organization_id:
            raise PermissionError()
        await require_workspace(session, actor_id, workspace.id, Permission.MEMBER_MANAGE)


async def create_invitation(
    session: AsyncSession,
    actor_id: UUID,
    organization_id: UUID,
    email: str,
    *,
    workspace_id: UUID | None = None,
    workspace_role: WorkspaceRole | None = None,
    organization_role: OrganizationRole | None = None,
    lifetime: timedelta = timedelta(days=7),
) -> tuple[Invitation, str]:
    email = await session.scalar(select(func.lower(func.btrim(email))))
    if not email or lifetime <= timedelta(0):
        raise Conflict("An invitee email and positive invitation lifetime are required")
    org_invite = workspace_id is None and organization_role is not None and workspace_role is None
    workspace_invite = (
        workspace_id is not None and workspace_role is not None and organization_role is None
    )
    if not (org_invite or workspace_invite):
        raise Conflict("Supply exactly one role for the invitation target")
    await lock_users(session, actor_id)
    await lock_organization(session, organization_id)
    raw = secrets.token_urlsafe(32)
    invitation = Invitation(
        organization_id=organization_id,
        invited_by=actor_id,
        email=email,
        workspace_id=workspace_id,
        workspace_role=workspace_role,
        organization_role=organization_role,
        expires_at=datetime.now(UTC) + lifetime,
        token_hash=hashlib.sha256(raw.encode()).hexdigest(),
    )
    await _authorize(session, actor_id, invitation)
    session.add(invitation)
    await session.flush()
    return invitation, raw


async def accept_invitation(session: AsyncSession, actor_id: UUID, raw: str) -> Invitation:
    """Recheck the inviter's current authority before consuming the single-use token."""
    digest = hashlib.sha256(raw.encode()).hexdigest()
    target = (
        await session.execute(
            select(Invitation.id, Invitation.invited_by, Invitation.organization_id).where(
                Invitation.token_hash == digest
            )
        )
    ).one_or_none()
    if target is None:
        raise Conflict("Invalid invitation")
    await lock_users(session, actor_id, target.invited_by)
    await lock_organization(session, target.organization_id)
    invitation = await session.get(
        Invitation, target.id, with_for_update=True, populate_existing=True
    )
    if invitation is None or invitation.status != InvitationStatus.PENDING or invitation.is_expired:
        raise Conflict("Invitation is no longer available")
    verified = await session.scalar(
        select(User.id).where(
            User.id == actor_id,
            User.is_active,
            User.is_verified,
            func.lower(func.btrim(User.email)) == invitation.email,
        )
    )
    if verified is None:
        raise PermissionError("A verified account matching the invitation is required")
    await _authorize(session, target.invited_by, invitation)
    if invitation.workspace_id is None:
        await grant_organization_membership(
            session,
            target.invited_by,
            target.organization_id,
            actor_id,
            invitation.organization_role,
        )
    else:
        await grant_workspace_membership(
            session, target.invited_by, invitation.workspace_id, actor_id, invitation.workspace_role
        )
    invitation.status = InvitationStatus.ACCEPTED
    invitation.accepted_by = actor_id
    invitation.accepted_at = datetime.now(UTC)
    await session.flush()
    return invitation


async def revoke_invitation(session: AsyncSession, actor_id: UUID, invitation_id: UUID):
    org_id = await session.scalar(
        select(Invitation.organization_id).where(Invitation.id == invitation_id)
    )
    if org_id is None:
        raise PermissionError()
    await lock_users(session, actor_id)
    await lock_organization(session, org_id)
    invitation = await session.get(
        Invitation, invitation_id, with_for_update=True, populate_existing=True
    )
    await _authorize(session, actor_id, invitation)
    if invitation.status != InvitationStatus.PENDING:
        raise Conflict("Only pending invitations can be revoked")
    invitation.status = InvitationStatus.REVOKED
    await session.flush()


async def list_organization_invitations(db, actor_id, organization_id, limit, offset, status=None):
    await require_org(db, actor_id, organization_id, OrganizationPermission.MANAGE_MEMBERS)
    query = select(Invitation).where(
        Invitation.organization_id == organization_id, Invitation.workspace_id.is_(None)
    )
    permitted = permitted_organization_ids(actor_id, OrganizationPermission.MANAGE_MEMBERS)
    privileged = permitted_organization_ids(actor_id, OrganizationPermission.MANAGE_ADMINS)
    query = query.where(
        Invitation.organization_id.in_(permitted),
        (Invitation.organization_role == OrganizationRole.MEMBER)
        | Invitation.organization_id.in_(privileged),
    )
    return await _page(db, query, limit, offset, status)


async def list_workspace_invitations(db, actor_id, workspace_id, limit, offset, status=None):
    await require_workspace(db, actor_id, workspace_id, Permission.INVITATION_VIEW)
    return await _page(
        db,
        select(Invitation).where(
            Invitation.workspace_id == workspace_id,
            Invitation.workspace_id.in_(
                permitted_workspace_ids(actor_id, Permission.INVITATION_VIEW)
            ),
        ),
        limit,
        offset,
        status,
    )


async def _page(db, query, limit, offset, status):
    if status is not None:
        query = query.where(Invitation.status == status)
    return (await db.scalars(query.order_by(Invitation.id).limit(limit).offset(offset))).all()
