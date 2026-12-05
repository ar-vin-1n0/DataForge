"""PostgreSQL integration tests. Each test owns and cleans up its committed fixtures."""

import asyncio
import unittest
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.core.config import settings
from app.core.exceptions import Conflict
from app.core.permissions import (
    OrganizationPermission,
    Permission,
    has_organization_permission,
    has_workspace_permission,
)
from app.models import (
    Invitation,
    Organization,
    OrganizationMember,
    RefreshToken,
    User,
    WorkspaceMember,
)
from app.models.enums import InvitationStatus, OrganizationRole, WorkspaceRole
from app.services.accounts import deactivate_account
from app.services.invitations import (
    accept_invitation,
    create_invitation,
    revoke_invitation,
)
from app.services.memberships import (
    change_organization_membership,
    change_workspace_membership,
    grant_organization_membership,
    grant_workspace_membership,
)
from app.services.organizations import (
    create_organization,
    set_organization_active,
    transfer_ownership,
)
from app.services.refresh_tokens import (
    issue_refresh_token,
    logout_refresh_token,
    rotate_refresh_token,
)
from app.services.workspaces import (
    create_workspace,
    recover_workspace_admin,
    set_workspace_archived,
)
from sqlalchemy import delete, func, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel import select


class LifecycleTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = create_async_engine(settings.database_url)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        self.addAsyncCleanup(self.engine.dispose)
        self.ttl = timedelta(hours=1)
        key = uuid4().hex
        self.people = [
            User(
                username=f"{key}{i}",
                email=f"{key}{i}@Example.Test",
                hashed_password="fixture",
                is_verified=True,
            )
            for i in range(4)
        ]
        self.owner, self.admin, self.member, self.guest = [u.id for u in self.people]
        async with self.sessions.begin() as s:
            s.add_all(self.people)
            await s.flush()
            org = await create_organization(s, self.owner, "Lifecycle", key)
            self.org = org.id
            self.ws = (await create_workspace(s, self.owner, self.org, "Workspace", "ws")).id
            await grant_organization_membership(
                s, self.owner, self.org, self.admin, OrganizationRole.ADMIN
            )
            await grant_organization_membership(
                s, self.owner, self.org, self.member, OrganizationRole.MEMBER
            )
        self.addAsyncCleanup(self.cleanup_rows)

    async def cleanup_rows(self):
        async with self.sessions.begin() as s:
            await s.execute(delete(Organization).where(Organization.id == self.org))
            await s.execute(delete(User).where(User.id.in_([u.id for u in self.people])))

    async def call(self, operation, *args, **kwargs):
        async with self.sessions.begin() as s:
            return await operation(s, *args, **kwargs)

    async def invite(self, **kwargs):
        return await self.call(
            create_invitation, self.owner, self.org, self.people[3].email, **kwargs
        )

    async def rotate(self, raw):
        async with self.sessions() as s:
            return await rotate_refresh_token(s, raw, self.ttl)

    async def logout(self, raw):
        async with self.sessions() as s:
            await logout_refresh_token(s, raw)

    async def test_case_insensitive_email_and_database_updated_at(self):
        with self.assertRaises(IntegrityError):
            async with self.sessions.begin() as s:
                s.add(
                    User(
                        username=uuid4().hex,
                        email=self.people[0].email.upper(),
                        hashed_password="fixture",
                    )
                )
        async with self.sessions.begin() as s:
            initial = await s.scalar(select(User.updated_at).where(User.id == self.owner))
            changed = await s.scalar(
                update(User)
                .where(User.id == self.owner)
                .values(full_name="Changed")
                .returning(User.updated_at)
            )
            self.assertGreater(changed, initial)

    async def test_archived_workspace_read_only_and_restore(self):
        await self.call(set_workspace_archived, self.owner, self.ws, True)
        self.assertTrue(
            await self.call(has_workspace_permission, self.owner, self.ws, Permission.DATASET_READ)
        )
        self.assertFalse(
            await self.call(
                has_workspace_permission, self.owner, self.ws, Permission.DATASET_UPDATE
            )
        )
        with self.assertRaises(PermissionError):
            await self.call(
                grant_workspace_membership, self.owner, self.ws, self.member, WorkspaceRole.EDITOR
            )
        with self.assertRaises(PermissionError):
            await self.call(set_workspace_archived, self.admin, self.ws, False)
        await self.call(set_workspace_archived, self.owner, self.ws, False)
        self.assertTrue(
            await self.call(
                has_workspace_permission, self.owner, self.ws, Permission.DATASET_UPDATE
            )
        )

    async def test_inactive_principals_and_tenants(self):
        await self.call(
            grant_workspace_membership, self.owner, self.ws, self.member, WorkspaceRole.EDITOR
        )
        await self.call(deactivate_account, self.member)
        self.assertFalse(
            await self.call(has_workspace_permission, self.member, self.ws, Permission.DATASET_READ)
        )
        self.assertFalse(
            await self.call(
                has_organization_permission, self.member, self.org, OrganizationPermission.VIEW
            )
        )
        await self.call(set_organization_active, self.owner, self.org, False)
        self.assertFalse(
            await self.call(has_workspace_permission, self.owner, self.ws, Permission.DATASET_READ)
        )
        self.assertFalse(
            await self.call(
                has_organization_permission, self.owner, self.org, OrganizationPermission.UPDATE
            )
        )
        with self.assertRaises(PermissionError):
            await self.call(set_organization_active, self.admin, self.org, True)
        await self.call(set_organization_active, self.owner, self.org, True)

    async def test_last_owner_and_workspace_admin(self):
        for role in (None, OrganizationRole.ADMIN):
            with self.assertRaisesRegex(ValueError, "owner"):
                await self.call(
                    change_organization_membership, self.owner, self.org, self.owner, role
                )
        with self.assertRaisesRegex(ValueError, "owner"):
            await self.call(deactivate_account, self.owner)
        for role in (None, WorkspaceRole.EDITOR):
            with self.assertRaisesRegex(ValueError, "administrator"):
                await self.call(change_workspace_membership, self.owner, self.ws, self.owner, role)
        await self.call(transfer_ownership, self.owner, self.org, self.admin)
        with self.assertRaisesRegex(ValueError, "administrator"):
            await self.call(change_organization_membership, self.admin, self.org, self.owner, None)
        with self.assertRaisesRegex(ValueError, "administrator"):
            await self.call(deactivate_account, self.owner)

    async def test_role_escalation_and_ownership_transfer(self):
        with self.assertRaises(PermissionError):
            await self.call(transfer_ownership, self.admin, self.org, self.admin)
        with self.assertRaises(PermissionError):
            await self.call(
                change_organization_membership,
                self.admin,
                self.org,
                self.member,
                OrganizationRole.ADMIN,
            )
        with self.assertRaises(PermissionError):
            await self.call(change_organization_membership, self.admin, self.org, self.owner, None)
        await self.call(transfer_ownership, self.owner, self.org, self.member)
        async with self.sessions() as s:
            self.assertEqual(
                (await s.get(OrganizationMember, (self.org, self.owner))).role,
                OrganizationRole.ADMIN,
            )
            self.assertEqual(
                (await s.get(OrganizationMember, (self.org, self.member))).role,
                OrganizationRole.OWNER,
            )

    async def test_recovery_only_for_unmanaged_workspace(self):
        with self.assertRaises(ValueError):
            await self.call(recover_workspace_admin, self.owner, self.ws, self.member)
        # Simulate a workspace created before creator memberships were initialized.
        async with self.sessions.begin() as s:
            await s.execute(delete(WorkspaceMember).where(WorkspaceMember.workspace_id == self.ws))
        with self.assertRaises(PermissionError):
            await self.call(recover_workspace_admin, self.admin, self.ws, self.member)
        await self.call(recover_workspace_admin, self.owner, self.ws, self.member)
        self.assertTrue(
            await self.call(
                has_workspace_permission, self.member, self.ws, Permission.MEMBER_MANAGE
            )
        )

    async def test_concurrent_owner_demotions(self):
        await self.call(
            change_organization_membership, self.owner, self.org, self.admin, OrganizationRole.OWNER
        )
        # Distinct user rows. The organization lock protects the multi-row invariant.
        results = await asyncio.gather(
            *(
                self.call(
                    change_organization_membership, uid, self.org, uid, OrganizationRole.ADMIN
                )
                for uid in (self.owner, self.admin)
            ),
            return_exceptions=True,
        )
        self.assertCountEqual([type(result) for result in results], [type(None), Conflict])
        async with self.sessions() as s:
            self.assertEqual(
                await s.scalar(
                    select(func.count())
                    .select_from(OrganizationMember)
                    .where(
                        OrganizationMember.organization_id == self.org,
                        OrganizationMember.role == OrganizationRole.OWNER,
                    )
                ),
                1,
            )

    async def test_concurrent_workspace_admin_removals(self):
        await self.call(
            grant_workspace_membership, self.owner, self.ws, self.admin, WorkspaceRole.ADMIN
        )
        results = await asyncio.gather(
            self.call(
                change_workspace_membership, self.owner, self.ws, self.owner, WorkspaceRole.VIEWER
            ),
            self.call(change_organization_membership, self.owner, self.org, self.admin, None),
            return_exceptions=True,
        )
        self.assertCountEqual([type(result) for result in results], [type(None), Conflict])
        async with self.sessions() as s:
            self.assertEqual(
                await s.scalar(
                    select(func.count())
                    .select_from(WorkspaceMember)
                    .where(
                        WorkspaceMember.workspace_id == self.ws,
                        WorkspaceMember.role == WorkspaceRole.ADMIN,
                    )
                ),
                1,
            )

    async def test_unverified_recipient_cannot_consume_invitation(self):
        inv, raw = await self.invite(organization_role=OrganizationRole.MEMBER)
        async with self.sessions.begin() as s:
            await s.execute(update(User).where(User.id == self.guest).values(is_verified=False))
        with self.assertRaises(PermissionError):
            await self.call(accept_invitation, self.guest, raw)
        async with self.sessions() as s:
            record = await s.get(Invitation, inv.id)
            self.assertEqual(record.status, InvitationStatus.PENDING)
            self.assertIsNone(record.accepted_at)
            self.assertIsNone(await s.get(OrganizationMember, (self.org, self.guest)))

    async def test_expired_revoked_and_mismatched_invitation(self):
        invitation, raw = await self.invite(organization_role=OrganizationRole.MEMBER)
        with self.assertRaises(PermissionError):
            await self.call(accept_invitation, self.member, raw)
        async with self.sessions.begin() as s:
            await s.execute(
                update(Invitation)
                .where(Invitation.id == invitation.id)
                .values(expires_at=datetime.now(UTC) - self.ttl)
            )
        with self.assertRaises(ValueError):
            await self.call(accept_invitation, self.guest, raw)
        inv, raw = await self.invite(organization_role=OrganizationRole.MEMBER)
        await self.call(revoke_invitation, self.owner, inv.id)
        with self.assertRaises(ValueError):
            await self.call(accept_invitation, self.guest, raw)

    async def test_inviter_authority_rechecked(self):
        _, raw = await self.call(
            create_invitation,
            self.admin,
            self.org,
            self.people[3].email,
            organization_role=OrganizationRole.MEMBER,
        )
        await self.call(
            change_organization_membership,
            self.owner,
            self.org,
            self.admin,
            OrganizationRole.MEMBER,
        )
        with self.assertRaises(PermissionError):
            await self.call(accept_invitation, self.guest, raw)
        async with self.sessions() as s:
            self.assertIsNone(await s.get(OrganizationMember, (self.org, self.guest)))

    async def test_concurrent_invitation_acceptance(self):
        inv, raw = await self.invite(organization_role=OrganizationRole.MEMBER)
        results = await asyncio.gather(
            *(self.call(accept_invitation, self.guest, raw) for _ in range(2)),
            return_exceptions=True,
        )
        self.assertCountEqual([type(result) for result in results], [Invitation, Conflict])
        async with self.sessions() as s:
            accepted = await s.get(Invitation, inv.id)
            self.assertEqual(accepted.status, InvitationStatus.ACCEPTED)
            self.assertEqual(accepted.accepted_by, self.guest)
            self.assertIsNotNone(accepted.accepted_at)
            self.assertEqual(accepted.email, self.people[3].email.lower())
        _, raw = await self.invite(workspace_id=self.ws, workspace_role=WorkspaceRole.EDITOR)
        await self.call(accept_invitation, self.guest, raw)
        self.assertTrue(
            await self.call(
                has_workspace_permission, self.guest, self.ws, Permission.DATASET_UPDATE
            )
        )

    async def test_logout_and_concurrent_rotation(self):
        raw = await self.call(issue_refresh_token, self.owner, self.ttl)
        other = await self.call(issue_refresh_token, self.owner, self.ttl)
        replacement, _ = await asyncio.gather(self.rotate(raw), self.logout(raw))
        if replacement:
            self.assertIsNone(await self.rotate(replacement))
        self.assertIsNone(await self.rotate(raw))
        self.assertIsNotNone(await self.rotate(other))

    async def test_absolute_session_expiration(self):
        raw = await self.call(
            issue_refresh_token, self.owner, self.ttl, absolute_lifetime=timedelta(minutes=3)
        )
        async with self.sessions() as s:
            initial = (
                await s.scalars(select(RefreshToken).where(RefreshToken.user_id == self.owner))
            ).one()
        self.assertEqual(initial.expires_at, initial.family_expires_at)
        raw = await self.rotate(raw)
        self.assertIsNotNone(raw)
        async with self.sessions.begin() as s:
            latest = (
                await s.scalars(
                    select(RefreshToken).where(
                        RefreshToken.family_id == initial.family_id,
                        RefreshToken.revoked_at.is_(None),
                    )
                )
            ).one()
            self.assertEqual(latest.family_expires_at, initial.family_expires_at)
            self.assertEqual(latest.expires_at, initial.family_expires_at)
            past = datetime.now(UTC) - self.ttl
            await s.execute(
                update(RefreshToken)
                .where(RefreshToken.family_id == initial.family_id)
                .values(expires_at=past, family_expires_at=past)
            )
        self.assertIsNone(await self.rotate(raw))


if __name__ == "__main__":
    unittest.main()
