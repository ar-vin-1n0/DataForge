import hashlib
import unittest
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import selectinload
from sqlmodel import select

from app.core.config import settings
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
    Workspace,
    WorkspaceMember,
)
from app.models.enums import InvitationStatus, OrganizationRole, WorkspaceRole
from app.services.memberships import grant_workspace_membership
from app.services.refresh_tokens import issue_refresh_token, rotate_refresh_token


class TenantModelsTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = create_async_engine(settings.database_url)
        self.addAsyncCleanup(self.engine.dispose)
        self.connection = await self.engine.connect()
        self.addAsyncCleanup(self.connection.close)
        outer = await self.connection.begin()
        self.addAsyncCleanup(outer.rollback)
        self.db = AsyncSession(
            bind=self.connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        )
        self.addAsyncCleanup(self.db.close)
        suffix = uuid4().hex
        self.user = User(username=suffix, email=f"{suffix}@example.test", hashed_password="fixture")
        self.db.add(self.user)
        await self.db.flush()
        self.org = Organization(name="Shop", slug=suffix, created_by=self.user.id)
        self.other_org = Organization(name="Lab", slug=f"lab-{suffix}", created_by=self.user.id)
        self.db.add_all([self.org, self.other_org])
        await self.db.flush()
        self.membership = OrganizationMember(
            organization_id=self.org.id, user_id=self.user.id, role=OrganizationRole.OWNER
        )
        self.workspace = Workspace(
            organization_id=self.org.id, created_by=self.user.id, name="Inventory", slug="data"
        )
        self.other_workspace = Workspace(
            organization_id=self.other_org.id, created_by=self.user.id, name="Samples", slug="data"
        )
        self.db.add_all([self.membership, self.workspace, self.other_workspace])
        await self.db.commit()

    async def rejected(self, instance):
        with self.assertRaises(IntegrityError):
            async with self.db.begin_nested():
                self.db.add(instance)
                await self.db.flush()

    async def test_tenant_memberships_and_permissions(self):
        uid, wid = self.user.id, self.workspace.id
        self.assertTrue(
            await has_organization_permission(
                self.db, uid, self.org.id, OrganizationPermission.MANAGE_MEMBERS
            )
        )
        self.assertFalse(
            await has_workspace_permission(self.db, uid, wid, Permission.WORKSPACE_VIEW)
        )
        member = WorkspaceMember(user_id=uid, workspace=self.workspace)
        self.db.add(member)
        await self.db.flush()
        self.assertEqual(member.organization_id, self.org.id)
        self.assertEqual(member.role, WorkspaceRole.VIEWER)
        self.assertTrue(await has_workspace_permission(self.db, uid, wid, Permission.DATASET_READ))
        self.assertFalse(
            await has_workspace_permission(self.db, uid, wid, Permission.DATASET_UPDATE)
        )
        member.role = WorkspaceRole.EDITOR
        await self.db.flush()
        self.assertTrue(
            await has_workspace_permission(self.db, uid, wid, Permission.DATASET_UPDATE)
        )
        self.assertFalse(
            await has_workspace_permission(self.db, uid, wid, Permission.DATASET_PUBLISH)
        )

        user = await self.db.scalar(
            select(User)
            .where(User.id == uid)
            .options(selectinload(User.workspaces), selectinload(User.organizations))
        )
        self.assertEqual(user.workspaces, [self.workspace])
        self.assertEqual(user.organizations, [self.org])
        await self.rejected(
            WorkspaceMember(
                user_id=uid, organization_id=self.other_org.id, workspace_id=self.other_workspace.id
            )
        )
        await self.rejected(
            WorkspaceMember(
                user_id=uid, organization_id=self.org.id, workspace_id=self.other_workspace.id
            )
        )
        await self.db.delete(self.membership)
        await self.db.flush()
        self.assertFalse(await has_workspace_permission(self.db, uid, wid, Permission.DATASET_READ))

    async def test_one_user_has_independent_roles_in_two_organizations(self):
        uid = self.user.id
        self.db.add(OrganizationMember(organization_id=self.other_org.id, user_id=uid))
        await self.db.flush()
        self.db.add_all(
            [
                WorkspaceMember(workspace=self.workspace, user_id=uid, role=WorkspaceRole.VIEWER),
                WorkspaceMember(
                    workspace=self.other_workspace, user_id=uid, role=WorkspaceRole.CONTRIBUTOR
                ),
            ]
        )
        await self.db.flush()
        user = await self.db.scalar(
            select(User)
            .where(User.id == uid)
            .options(selectinload(User.workspaces), selectinload(User.organizations))
        )
        self.assertEqual({org.id for org in user.organizations}, {self.org.id, self.other_org.id})
        self.assertEqual(
            {ws.id for ws in user.workspaces}, {self.workspace.id, self.other_workspace.id}
        )
        self.assertTrue(
            await has_workspace_permission(
                self.db, uid, self.other_workspace.id, Permission.DATASET_CREATE
            )
        )
        self.assertFalse(
            await has_workspace_permission(
                self.db, uid, self.workspace.id, Permission.DATASET_CREATE
            )
        )
        self.assertFalse(
            await has_organization_permission(
                self.db, uid, self.other_org.id, OrganizationPermission.MANAGE_MEMBERS
            )
        )

    async def test_uniqueness_and_scoped_invitations(self):
        await self.rejected(
            Workspace(
                name="Duplicate", slug="data", organization_id=self.org.id, created_by=self.user.id
            )
        )
        base = {
            "email": "guest@example.test",
            "invited_by": self.user.id,
            "expires_at": datetime.now(UTC) + timedelta(days=1),
        }
        org_invite = Invitation(
            **base,
            token_hash=uuid4().hex,
            organization_id=self.org.id,
            organization_role=OrganizationRole.MEMBER,
        )
        workspace_invite = Invitation(
            **base,
            token_hash=uuid4().hex,
            organization_id=self.org.id,
            workspace_id=self.workspace.id,
            workspace_role=WorkspaceRole.CONTRIBUTOR,
        )
        self.db.add_all([org_invite, workspace_invite])
        await self.db.flush()
        self.assertEqual(workspace_invite.status, InvitationStatus.PENDING)
        await self.rejected(
            Invitation(
                **base,
                token_hash=uuid4().hex,
                organization_id=self.org.id,
                workspace_id=self.other_workspace.id,
                workspace_role=WorkspaceRole.ADMIN,
            )
        )
        await self.rejected(
            Invitation(
                **base,
                token_hash=uuid4().hex,
                organization_id=self.org.id,
                workspace_role=WorkspaceRole.ADMIN,
            )
        )

    async def test_grant_requires_workspace_admin_and_organization_membership(self):
        admin, wid = self.user.id, self.workspace.id
        suffix = uuid4().hex
        guest = User(username=suffix, email=f"{suffix}@example.test", hashed_password="fixture")
        self.db.add(guest)
        await self.db.flush()
        with self.assertRaises(PermissionError):
            await grant_workspace_membership(self.db, admin, wid, guest.id, WorkspaceRole.EDITOR)
        self.db.add(
            WorkspaceMember(workspace=self.workspace, user_id=admin, role=WorkspaceRole.ADMIN)
        )
        await self.db.flush()
        with self.assertRaises(ValueError):
            await grant_workspace_membership(self.db, admin, wid, guest.id, WorkspaceRole.EDITOR)
        self.db.add(OrganizationMember(organization_id=self.org.id, user_id=guest.id))
        await self.db.flush()
        await grant_workspace_membership(self.db, admin, wid, guest.id, WorkspaceRole.EDITOR)
        self.assertTrue(
            await has_workspace_permission(self.db, guest.id, wid, Permission.DATASET_UPDATE)
        )
        self.assertFalse(
            await has_workspace_permission(
                self.db, guest.id, self.other_workspace.id, Permission.DATASET_READ
            )
        )

    async def test_bridge_keys_and_role_labels(self):
        uid = self.user.id
        async with self.db.begin_nested():
            self.db.add(WorkspaceMember(user_id=uid, workspace=self.workspace))
            await self.db.flush()
        for statement in [
            insert(OrganizationMember).values(organization_id=self.org.id, user_id=uid),
            insert(WorkspaceMember).values(
                organization_id=self.org.id, workspace_id=self.workspace.id, user_id=uid
            ),
        ]:
            with self.assertRaises(IntegrityError):
                async with self.db.begin_nested():
                    await self.db.execute(statement)
        self.assertEqual([role.value for role in OrganizationRole], ["owner", "admin", "member"])
        self.assertEqual(
            [role.value for role in WorkspaceRole], ["admin", "editor", "contributor", "viewer"]
        )

    async def test_refresh_rotation_and_replay(self):
        ttl = timedelta(hours=1)
        async with self.db.begin():
            raw = await issue_refresh_token(self.db, self.user.id, ttl)
            independent = await issue_refresh_token(self.db, self.user.id, ttl)
        replacement = await rotate_refresh_token(self.db, raw, ttl)
        self.assertIsNotNone(replacement)
        self.assertNotEqual(raw, replacement)
        async with self.db.begin():
            original = await self.db.scalar(
                select(RefreshToken)
                .where(RefreshToken.token_hash == hashlib.sha256(raw.encode()).hexdigest())
                .options(selectinload(RefreshToken.replacement))
            )
            self.assertEqual(original.family_id, original.replacement.family_id)
            self.assertIsNotNone(original.revoked_at)
            other = await self.db.scalar(
                select(RefreshToken).where(
                    RefreshToken.token_hash == hashlib.sha256(independent.encode()).hexdigest()
                )
            )
            with self.assertRaises(IntegrityError):
                async with self.db.begin_nested():
                    other.replacement = original
                    await self.db.flush()
        self.assertIsNone(await rotate_refresh_token(self.db, raw, ttl))
        self.assertIsNone(await rotate_refresh_token(self.db, replacement, ttl))
        self.assertIsNotNone(await rotate_refresh_token(self.db, independent, ttl))


if __name__ == "__main__":
    unittest.main()
