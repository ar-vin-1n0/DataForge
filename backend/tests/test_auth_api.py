import base64
import hashlib
import unittest
from ipaddress import IPv6Address
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

import httpx
import jwt
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel import select

from app.api.dependencies import CSRF_COOKIE, REFRESH_COOKIE
from app.core.config import settings
from app.core.permissions import WORKSPACE_PERMISSIONS, Permission
from app.database.connection import get_db
from app.main import app
from app.models import AuthSession, Organization, RefreshToken, User
from app.models.enums import OrganizationRole, WorkspaceRole
from app.services.accounts import deactivate_account
from app.services.memberships import grant_organization_membership
from app.services.organizations import create_organization
from app.services.workspaces import create_workspace

BASE = "/api/v1/auth"


class AuthAPITest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = create_async_engine(settings.database_url)
        self.addAsyncCleanup(self.engine.dispose)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        self.key = uuid4().hex
        self.org_ids = []

        async def db():
            async with self.sessions() as session:
                yield session

        app.dependency_overrides[get_db] = db
        self.addCleanup(app.dependency_overrides.pop, get_db)
        await self.enterAsyncContext(app.router.lifespan_context(app))
        self.addAsyncCleanup(self.clean_rows)
        self.client = await self.device()

    async def device(self):
        transport = httpx.ASGITransport(app=app, client=(str(IPv6Address(uuid4().int)), 443))
        return await self.enterAsyncContext(
            httpx.AsyncClient(transport=transport, base_url="https://test.example")
        )

    async def clean_rows(self):
        async with self.sessions.begin() as s:
            if self.org_ids:
                await s.execute(delete(Organization).where(Organization.id.in_(self.org_ids)))
            await s.execute(delete(User).where(User.username.startswith(self.key)))

    def data(self, suffix=""):
        return {
            "username": self.key + suffix,
            "email": self.key + suffix + "@example.com",
            "password": "long enough test password",
        }

    async def register(self, suffix=""):
        res = await self.client.post(BASE + "/register", json=self.data(suffix))
        self.assertEqual(res.status_code, 201, res.text)
        self.assertNotIn("hashed_password", res.json())
        return UUID(res.json()["id"])

    async def login(self, client, suffix=""):
        data = self.data(suffix)
        res = await client.post(
            BASE + "/login", json={"email": data["email"].upper(), "password": data["password"]}
        )
        self.assertEqual(res.status_code, 200, res.text)
        self.assertNotIn("refresh_token", res.json())
        self.assertEqual(res.headers["cache-control"], "no-store")
        return {"Authorization": "Bearer " + res.json()["access_token"]}

    def csrf(self, client):
        return {"X-CSRF-Token": client.cookies[CSRF_COOKIE]}

    async def test_register_login_and_validation(self):
        uid = await self.register()
        data = self.data()
        duplicate = await self.client.post(
            BASE + "/register",
            json={**data, "email": data["email"].upper(), "username": self.key + "b"},
        )
        self.assertEqual(duplicate.status_code, 409)
        invalid = await self.client.post(
            BASE + "/register", json={**data, "password": "ab", "is_active": True}
        )
        self.assertEqual(invalid.status_code, 422)
        self.assertNotIn('"input"', invalid.text)
        async with self.sessions() as s:
            self.assertTrue((await s.get(User, uid)).hashed_password.startswith("$argon2id$"))
        response = await self.client.post(
            BASE + "/login", json={"email": data["email"], "password": "wrong"}
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual((await self.client.get(BASE + "/me")).status_code, 401)
        headers = await self.login(self.client)
        me = await self.client.get(BASE + "/me", headers=headers)
        self.assertEqual(me.json()["id"], str(uid))
        cookie = next(c for c in self.client.cookies.jar if c.name == REFRESH_COOKIE)
        self.assertTrue(cookie.secure)
        self.assertTrue(cookie.has_nonstandard_attr("HttpOnly"))
        self.assertEqual(cookie.get_nonstandard_attr("SameSite").lower(), "strict")
        self.assertEqual(cookie.path, "/")

    async def test_rotation_csrf_and_reuse_invalidates_access(self):
        await self.register()
        old_access = await self.login(self.client)
        old_cookie = self.client.cookies[REFRESH_COOKIE]
        old_csrf = self.csrf(self.client)
        for path in ("refresh", "logout"):
            self.assertEqual((await self.client.post(f"{BASE}/{path}")).status_code, 403)
        res = await self.client.post(BASE + "/refresh", headers=old_csrf)
        self.assertEqual(res.status_code, 200, res.text)
        self.assertNotEqual(old_cookie, self.client.cookies[REFRESH_COOKIE])
        self.assertEqual(
            (await self.client.post(BASE + "/refresh", headers=old_csrf)).status_code, 403
        )
        async with self.sessions() as s:
            row = await s.scalar(
                select(RefreshToken).where(
                    RefreshToken.token_hash == hashlib.sha256(old_cookie.encode()).hexdigest()
                )
            )
            self.assertIsNotNone(row.used_at)
            self.assertIsNotNone(row.replaced_by_id)
        replay = await self.device()
        replay.cookies.set(REFRESH_COOKIE, old_cookie)
        self.assertEqual((await replay.post(BASE + "/refresh", headers=old_csrf)).status_code, 401)
        for auth in (old_access, {"Authorization": "Bearer " + res.json()["access_token"]}):
            self.assertEqual((await self.client.get(BASE + "/me", headers=auth)).status_code, 401)

    async def test_device_ownership_logout_and_logout_all(self):
        await self.register()
        auth1 = await self.login(self.client)
        other_device = await self.device()
        auth2 = await self.login(other_device)
        listed = (await self.client.get(BASE + "/sessions", headers=auth1)).json()
        self.assertEqual(len(listed), 2)
        self.assertNotIn("token_hash", listed[0])
        await self.register("b")
        stranger = await self.device()
        stranger_auth = await self.login(stranger, "b")
        sid = jwt.decode(auth2["Authorization"].split()[1], options={"verify_signature": False})[
            "sid"
        ]
        path = BASE + "/sessions/" + sid
        self.assertEqual((await stranger.delete(path, headers=stranger_auth)).status_code, 404)
        self.assertEqual((await self.client.delete(path, headers=auth1)).status_code, 204)
        self.assertEqual((await other_device.get(BASE + "/me", headers=auth2)).status_code, 401)
        self.assertEqual((await self.client.get(BASE + "/me", headers=auth1)).status_code, 200)
        self.assertEqual(
            (await self.client.post(BASE + "/logout", headers=self.csrf(self.client))).status_code,
            204,
        )
        self.assertNotIn(REFRESH_COOKIE, self.client.cookies)
        self.assertEqual((await self.client.get(BASE + "/me", headers=auth1)).status_code, 401)
        auth1 = await self.login(self.client)
        auth2 = await self.login(other_device)
        self.assertEqual(
            (await self.client.post(BASE + "/logout-all", headers=auth1)).status_code, 204
        )
        self.assertEqual(
            (
                await other_device.post(BASE + "/refresh", headers=self.csrf(other_device))
            ).status_code,
            401,
        )
        self.assertEqual((await other_device.get(BASE + "/me", headers=auth2)).status_code, 401)
        self.assertEqual((await stranger.get(BASE + "/me", headers=stranger_auth)).status_code, 200)

    async def test_claims_deactivation_and_cache_outage(self):
        uid = await self.register()
        auth = await self.login(self.client)
        token = auth["Authorization"].split()[1]
        payload = jwt.decode(token, options={"verify_signature": False})
        for override in (
            {"exp": 1},
            {"aud": "another-api"},
            {"token_use": "refresh"},
            {"sid": str(uuid4())},
        ):
            bad = jwt.encode(
                {**payload, **override}, settings.jwt_secret.get_secret_value(), algorithm="HS256"
            )
            self.assertEqual(
                (
                    await self.client.get(BASE + "/me", headers={"Authorization": "Bearer " + bad})
                ).status_code,
                401,
            )
        async with self.sessions.begin() as s:
            await deactivate_account(s, uid)
            self.assertIsNotNone((await s.get(AuthSession, UUID(payload["sid"]))).revoked_at)
        with patch.object(app.state.redis, "mget", AsyncMock(side_effect=RedisConnectionError())):
            self.assertEqual((await self.client.get(BASE + "/me", headers=auth)).status_code, 401)
        with patch.object(app.state.redis, "eval", AsyncMock(side_effect=RedisConnectionError())):
            self.assertEqual(
                (
                    await self.client.post(
                        BASE + "/login", json={"email": self.data()["email"], "password": "invalid"}
                    )
                ).status_code,
                503,
            )

    async def test_login_rate_limit(self):
        # Preload nine attempts to keep this integration test inexpensive.
        email = self.data()["email"]
        bucket = "dataforge:auth:login-account:" + hashlib.sha256(email.encode()).hexdigest()
        await app.state.redis.set(bucket, 9, ex=60)
        for expected in (401, 429):
            res = await self.client.post(
                BASE + "/login", json={"email": email, "password": "invalid"}
            )
            self.assertEqual(res.status_code, expected, res.text)
        self.assertGreater(int(res.headers["retry-after"]), 0)

    async def test_scalar_oauth_code_exchange(self):
        await self.register()
        scalar = await self.client.get("/scalar")
        self.assertEqual(scalar.status_code, 200)
        self.assertIn("Scalar.createApiReference", scalar.text)
        spec = (await self.client.get("/openapi.json")).json()
        flow = spec["components"]["securitySchemes"]["DataForgeOAuth2"]["flows"][
            "authorizationCode"
        ]
        self.assertEqual(spec["paths"][BASE + "/me"]["get"]["security"], [{"DataForgeOAuth2": []}])
        verifier = uuid4().hex + uuid4().hex
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .decode()
            .rstrip("=")
        )
        params = {
            "client_id": "dataforge-scalar",
            "redirect_uri": settings.oauth_redirect_uri,
            "state": uuid4().hex,
            "response_type": "code",
            "code_challenge_method": "S256",
            "code_challenge": challenge,
        }
        authorize = "/" + flow["authorizationUrl"]
        self.assertEqual((await self.client.get(authorize, params=params)).status_code, 200)
        self.assertEqual(
            (
                await self.client.get(
                    authorize, params={**params, "redirect_uri": "https://example.org/"}
                )
            ).status_code,
            400,
        )
        form = self.data()
        form.pop("username")
        self.assertEqual(
            (await self.client.post(authorize, params=params, data=form)).status_code, 403
        )
        approval = await self.client.post(
            authorize,
            params=params,
            data=form,
            headers={"Origin": str(settings.oauth_public_origin).rstrip("/")},
        )
        self.assertEqual(approval.status_code, 303, approval.text)
        callback = parse_qs(urlsplit(approval.headers["location"]).query)
        self.assertEqual(callback["state"], [params["state"]])
        exchange = {
            "code": callback["code"][0],
            "grant_type": "authorization_code",
            "client_id": params["client_id"],
            "redirect_uri": params["redirect_uri"],
            "code_verifier": verifier,
        }
        token_url = "/" + flow["tokenUrl"]
        wrong = await self.client.post(token_url, data={**exchange, "code_verifier": "a" * 43})
        self.assertEqual(wrong.json(), {"error": "invalid_grant"})
        token = await self.client.post(token_url, data=exchange)
        self.assertEqual(token.status_code, 200, token.text)
        self.assertEqual((await self.client.post(token_url, data=exchange)).status_code, 400)
        headers = {"Authorization": "Bearer " + token.json()["access_token"]}
        self.assertEqual((await self.client.get(BASE + "/me", headers=headers)).status_code, 200)
        self.assertEqual(
            (await self.client.post(BASE + "/logout-all", headers=headers)).status_code, 204
        )
        self.assertEqual((await self.client.get(BASE + "/me", headers=headers)).status_code, 401)

    async def test_workspace_dependency_and_role_matrix(self):
        owner, viewer = await self.register(), await self.register("v")
        owner_auth = await self.login(self.client)
        viewer_device = await self.device()
        viewer_auth = await self.login(viewer_device, "v")
        async with self.sessions.begin() as s:
            org = await create_organization(s, owner, "Test", self.key)
            self.org_ids.append(org.id)
            ws = await create_workspace(s, owner, org.id, "Test", self.key)
            await grant_organization_membership(s, owner, org.id, viewer, OrganizationRole.MEMBER)
        path = f"/api/v1/workspaces/{ws.id}"
        self.assertEqual((await self.client.get(path, headers=viewer_auth)).status_code, 403)
        body = {"user_id": str(viewer), "role": "viewer"}
        self.assertEqual(
            (await self.client.post(path + "/members", json=body, headers=owner_auth)).status_code,
            201,
        )
        self.assertEqual((await self.client.get(path, headers=viewer_auth)).status_code, 200)
        self.assertEqual(
            (await self.client.post(path + "/members", json=body, headers=viewer_auth)).status_code,
            403,
        )
        for role in WorkspaceRole:
            perms = WORKSPACE_PERMISSIONS[role]
            self.assertIn(Permission.WORKSPACE_VIEW, perms)
            self.assertEqual(
                Permission.DATASET_UPDATE in perms,
                role in (WorkspaceRole.EDITOR, WorkspaceRole.ADMIN),
            )
            self.assertEqual(Permission.DATASET_PUBLISH in perms, role == WorkspaceRole.ADMIN)
            self.assertEqual(Permission.MEMBER_MANAGE in perms, role == WorkspaceRole.ADMIN)
