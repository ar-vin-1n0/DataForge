import asyncio
import base64
import hashlib
import re
import unittest
from ipaddress import IPv6Address
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

import httpx
import jwt
from app.api.dependencies import CSRF_COOKIE, REFRESH_COOKIE
from app.core.config import settings
from app.core.permissions import WORKSPACE_PERMISSIONS, Permission
from app.database.connection import get_db
from app.main import app
from app.models import AuthSession, Organization, RefreshToken, User
from app.models.enums import OrganizationRole, WorkspaceRole
from app.services import otp
from app.services.accounts import deactivate_account
from app.services.memberships import grant_organization_membership
from app.services.organizations import create_organization
from app.services.workspaces import create_workspace
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel import select

BASE = "/api/v1/auth"


class AuthAPITest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = create_async_engine(settings.database_url)
        self.addAsyncCleanup(self.engine.dispose)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        self.key = uuid4().hex
        self.org_ids = []
        self.mail = AsyncMock()
        mail = patch("app.services.notifications.email.send", self.mail)
        mail.start()
        self.addCleanup(mail.stop)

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
        challenge = self.confirmation(res)
        verified = await self.client.post(BASE + "/verify-email/confirm", json=challenge)
        self.assertEqual(verified.status_code, 200, verified.text)
        return UUID(verified.json()["id"])

    def confirmation(self, response):
        body = self.mail.await_args.args[2]
        code = re.search(r"code to .*? is (\d+)\.", body).group(1)
        self.assertNotIn(code, response.text)
        return {"challenge_id": response.json()["challenge_id"], "otp": code}

    async def login(self, client, suffix=""):
        data = self.data(suffix)
        # Simulate a subsequent device sign-in after its resend cooldown.
        await app.state.redis.delete(
            f"auth:otp:cooldown:login:{otp.digest('address', data['email'])}"
        )
        res = await client.post(
            BASE + "/login", json={"email": data["email"].upper(), "password": data["password"]}
        )
        self.assertEqual(res.status_code, 200, res.text)
        self.assertNotIn("access_token", res.json())
        res = await client.post(BASE + "/login/confirm", json=self.confirmation(res))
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
        pending = parse_qs(urlsplit(approval.headers["location"]).query)
        self.assertNotIn("code", pending)
        prompt = approval.headers["location"]
        code = re.search(r" is (\d+)\.", self.mail.await_args.args[2]).group(1)
        json_replay = await self.client.post(
            BASE + "/login/confirm", json={"challenge_id": pending["challenge_id"][0], "otp": code}
        )
        self.assertEqual(json_replay.status_code, 401)
        approval = await self.client.post(
            prompt,
            data={**form, "password": code},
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

    async def test_codes_are_scoped_bounded_and_single_use(self):
        signup = await self.client.post(BASE + "/register", json=self.data())
        verify = self.confirmation(signup)
        credentials = {k: self.data()[k] for k in ("email", "password")}
        self.assertEqual(
            (await self.client.post(BASE + "/login", json=credentials)).status_code, 401
        )
        self.assertEqual(
            (await self.client.post(BASE + "/forgot-password/verify", json=verify)).status_code, 401
        )
        results = await asyncio.gather(
            *(self.client.post(BASE + "/verify-email/confirm", json=verify) for _ in range(2))
        )
        self.assertEqual(sorted(r.status_code for r in results), [200, 401])
        login = await self.client.post(BASE + "/login", json=credentials)
        confirm = self.confirmation(login)
        self.assertNotIn(REFRESH_COOKIE, self.client.cookies)
        again = await self.client.post(BASE + "/login", json=credentials)
        self.assertEqual(again.status_code, 429)
        self.assertIn("retry-after", again.headers)
        wrong = {**confirm, "otp": "xxxxxx"}
        for _ in range(settings.otp_max_attempts):
            self.assertEqual(
                (await self.client.post(BASE + "/login/confirm", json=wrong)).status_code, 401
            )
        self.assertEqual(
            (await self.client.post(BASE + "/login/confirm", json=confirm)).status_code, 401
        )

    async def test_recovery_rotates_password_and_revokes_existing_sessions(self):
        uid = await self.register()
        headers = await self.login(self.client)
        unknown = await self.client.post(
            BASE + "/forgot-password", json={"email": self.data("unknown")["email"]}
        )
        reset = await self.client.post(
            BASE + "/forgot-password", json={"email": self.data()["email"]}
        )
        self.assertEqual(reset.status_code, 200, reset.text)
        self.assertEqual(unknown.status_code, reset.status_code)
        self.assertEqual(unknown.json().keys(), reset.json().keys())
        self.assertEqual(unknown.json()["message"], reset.json()["message"])
        code = self.confirmation(reset)
        results = await asyncio.gather(
            *(self.client.post(BASE + "/forgot-password/verify", json=code) for _ in range(2))
        )
        self.assertEqual(sorted(r.status_code for r in results), [200, 401])
        payload = {
            "reset_token": next(r for r in results if r.status_code == 200).json()["reset_token"],
            "new_password": "replacement secure password",
        }
        results = await asyncio.gather(
            *(self.client.post(BASE + "/reset-password", json=payload) for _ in range(2))
        )
        self.assertEqual(sorted(r.status_code for r in results), [204, 401])
        self.assertEqual((await self.client.get(BASE + "/me", headers=headers)).status_code, 401)
        self.assertEqual(
            (await self.client.post(BASE + "/refresh", headers=self.csrf(self.client))).status_code,
            401,
        )
        async with self.sessions() as s:
            user = await s.get(User, uid)
            self.assertIsNotNone(user.email_verified_at)
            self.assertIsNotNone(user.password_changed_at)
            self.assertIsNotNone(user.last_login_at)

    async def test_scoped_tenant_routes_and_invitation_delivery(self):
        await self.register()
        owner = await self.login(self.client)
        member_id = await self.register("m")
        member = await self.login(await self.device(), "m")
        root = "/api/v1"
        tenant = await self.client.post(
            root + "/organizations", json={"name": "First", "slug": self.key}, headers=owner
        )
        self.assertEqual(tenant.status_code, 201, tenant.text)
        oid = tenant.json()["id"]
        self.org_ids.append(UUID(oid))
        org = f"{root}/organizations/{oid}"
        ws = await self.client.post(
            org + "/workspaces", json={"name": "Example", "slug": "test"}, headers=owner
        )
        self.assertEqual(ws.status_code, 201, ws.text)
        workspace = root + "/workspaces/" + ws.json()["id"]
        self.assertEqual((await self.client.get(org + "/members", headers=member)).status_code, 403)
        self.assertEqual(
            (await self.client.get(root + "/users/me/organizations", headers=member)).json(), []
        )
        invite = await self.client.post(
            root + "/invitations",
            json={
                "organization_id": oid,
                "organization_role": "member",
                "email": self.data("m")["email"],
            },
            headers=owner,
        )
        self.assertEqual(invite.status_code, 201, invite.text)
        token = self.mail.await_args.args[2].splitlines()[-1]
        self.assertNotIn(token, invite.text)
        self.assertNotIn("token_hash", invite.text)
        results = await asyncio.gather(
            *(
                self.client.post(
                    root + "/invitations/accept", json={"token": token}, headers=member
                )
                for _ in range(2)
            )
        )
        self.assertEqual(sorted(r.status_code for r in results), [200, 409])
        self.assertEqual((await self.client.get(org + "/workspaces", headers=member)).json(), [])
        self.assertEqual(
            (await self.client.get(workspace + "/invitations", headers=member)).status_code, 403
        )
        self.assertEqual(
            (
                await self.client.patch(
                    org + "/members/" + str(member_id), json={"role": "owner"}, headers=member
                )
            ).status_code,
            403,
        )
        self.assertEqual(
            (await self.client.get(org + "/members?limit=1", headers=member)).status_code, 200
        )
        self.assertEqual(
            (await self.client.post(workspace + "/archive", headers=owner)).status_code, 204
        )
        self.assertEqual(
            (
                await self.client.patch(workspace, json={"name": "Denied"}, headers=owner)
            ).status_code,
            403,
        )
        self.assertEqual(
            (await self.client.post(workspace + "/restore", headers=owner)).status_code, 204
        )
        self.assertEqual(
            (await self.client.patch(org, json={"description": "New"}, headers=owner)).json()[
                "name"
            ],
            "First",
        )
        self.assertEqual(
            (await self.client.get(root + "/workspaces?archived=false", headers=owner)).json()[0][
                "id"
            ],
            ws.json()["id"],
        )

    async def test_profile_password_change_and_deactivation(self):
        await self.register()
        headers = await self.login(self.client)
        me = "/api/v1/users/me"
        changed = await self.client.patch(me, json={"full_name": "Ada"}, headers=headers)
        self.assertEqual(changed.json()["full_name"], "Ada")
        new = "a different long password"
        body = {"current_password": "wrong", "new_password": new}
        self.assertEqual(
            (
                await self.client.post(me + "/change-password", json=body, headers=headers)
            ).status_code,
            403,
        )
        body["current_password"] = self.data()["password"]
        self.assertEqual(
            (
                await self.client.post(me + "/change-password", json=body, headers=headers)
            ).status_code,
            204,
        )
        self.assertEqual((await self.client.get(me, headers=headers)).status_code, 401)
        address = self.data()["email"]
        await app.state.redis.delete("auth:otp:cooldown:login:" + otp.digest("address", address))
        challenge = await self.client.post(
            BASE + "/login", json={"email": address, "password": new}
        )
        tokens = await self.client.post(BASE + "/login/confirm", json=self.confirmation(challenge))
        headers = {"Authorization": "Bearer " + tokens.json()["access_token"]}
        self.assertEqual(
            (
                await self.client.post(
                    me + "/deactivate", json={"current_password": new}, headers=headers
                )
            ).status_code,
            204,
        )
        self.assertEqual((await self.client.get(me, headers=headers)).status_code, 401)

    async def test_ingestion_workspace_lifecycle(self):
        import io
        import json

        from openpyxl import Workbook
        from pydantic import SecretStr

        uid = await self.register()
        self.client.headers.update(await self.login(self.client))
        async with self.sessions.begin() as db:
            org = await create_organization(db, uid, "Ingestion", self.key)
            self.org_ids.append(org.id)
            ws = await create_workspace(db, uid, org.id, "First", "first")
            other = await create_workspace(db, uid, org.id, "Other", "other")
        root = f"/api/v1/workspaces/{ws.id}/datasets"
        other_root = root.replace(str(ws.id), str(other.id))
        book = Workbook()
        book.active.append(["item", "qty"])
        book.active.append(["pear", 2])
        excel = io.BytesIO()
        book.save(excel)
        for name, content in [
            ("test.xlsx", excel.getvalue()),
            ("test.json", b'[{"item":"pear","qty":2}]'),
            ("test.csv", b"item,qty\npear,2\napple,10\n"),
        ]:
            res = await self.client.post(
                root + "/uploads", data={"name": "Fruit"}, files={"file": (name, content)}
            )
            self.assertEqual(res.status_code, 201, res.text)
            upload = res.json()
            path = root + "/" + upload["dataset_id"]
            self.assertEqual(
                (await self.client.get(path + "/preview?limit=1")).json()[0]["data"],
                {"item": "pear", "qty": 2},
            )
            suffix = "/uploads/" + upload["id"] + "/file"
            self.assertEqual((await self.client.get(root + suffix)).content, content)
            self.assertEqual((await self.client.get(other_root + suffix)).status_code, 404)
            self.assertEqual(
                (await self.client.get(path.replace(root, other_root) + "/records")).status_code,
                404,
            )
        self.assertEqual(len((await self.client.get(root + "/uploads")).json()), 3)
        bad = await self.client.post(
            root + "/uploads", data={"name": "bad"}, files={"file": ("bad.csv", b"a,a\n1,2")}
        )
        self.assertEqual(bad.status_code, 422)
        self.assertEqual(len((await self.client.get(root)).json()), 3)
        rows = (await self.client.get(path + "/records?sort=qty&descending=true&limit=1")).json()
        self.assertEqual(rows[0]["data"]["qty"], 10)
        record = path + "/records/" + rows[0]["id"]
        self.assertEqual(
            (await self.client.patch(record, json={"data": {"qty": "wrong"}})).status_code, 422
        )
        self.assertEqual(
            (await self.client.patch(record, json={"data": {"qty": 4}})).json()["data"]["item"],
            "apple",
        )
        self.assertEqual(len((await self.client.get(path + "/records?q=pear")).json()), 1)
        cols = (await self.client.get(path + "/columns")).json()
        qty = next(c for c in cols if c["name"] == "qty")
        column_url = path + "/columns/" + qty["id"]
        rejected = await self.client.put(column_url, json={"name": "units", "kind": "boolean"})
        self.assertEqual(rejected.status_code, 422)
        renamed = await self.client.put(column_url, json={"name": "units", "kind": "number"})
        self.assertEqual(renamed.status_code, 200, renamed.text)
        self.assertEqual((await self.client.get(record)).json()["data"]["units"], 4)
        self.assertEqual(qty["kind"], "integer")
        self.assertEqual(
            (await self.client.delete(path + "/columns/" + qty["id"])).status_code, 204
        )
        self.assertNotIn("units", (await self.client.get(record)).json()["data"])
        dsn = settings.database_url.set(drivername="postgresql").render_as_string(
            hide_password=False
        )
        sources = {
            str(ws.id): {
                "versions": {"type": "postgres", "dsn": dsn, "table": "alembic_version"},
                "feed": {"type": "rest", "url": "https://example.com/feed"},
            }
        }
        with patch.object(settings, "ingestion_connectors", SecretStr(json.dumps(sources))):
            res = await self.client.post(root + "/connectors", json={"connector": "versions"})
            self.assertEqual(res.status_code, 201, res.text)
            self.assertEqual(res.json()["row_count"], 1)
            with patch("app.services.connectors.rest_api.HTTPSConnection") as transport:
                upstream = transport.return_value.getresponse.return_value
                upstream.status = 200
                upstream.read.return_value = b'[{"value":true}]'
                res = await self.client.post(root + "/connectors", json={"connector": "feed"})
                self.assertEqual(res.status_code, 201, res.text)
                transport.return_value.request.assert_called_once_with("GET", "/feed", headers={})
            res = await self.client.post(other_root + "/connectors", json={"connector": "versions"})
            self.assertEqual(res.status_code, 404)
        self.assertEqual((await self.client.delete(path)).status_code, 204)
        self.assertEqual((await self.client.get(root + suffix)).status_code, 404)

    async def test_quality_transform_publish_workflow(self):
        uid = await self.register()
        self.client.headers.update(await self.login(self.client))
        async with self.sessions.begin() as db:
            org = await create_organization(db, uid, "Quality", self.key)
            self.org_ids.append(org.id)
            ws = await create_workspace(db, uid, org.id, "Workspace", "main")
            other = await create_workspace(db, uid, org.id, "Other", "other")
        root = f"/api/v1/workspaces/{ws.id}/datasets"
        upload = await self.client.post(
            root + "/uploads",
            data={"name": "Input"},
            files={
                "file": ("input.csv", b"group,qty,price,note\nA,2,3,x\nA,2,3,x\nA,,3,y\nB,5,1,z\n")
            },
        )
        self.assertEqual(upload.status_code, 201, upload.text)
        source = root + "/" + upload.json()["dataset_id"]
        rule = await self.client.post(
            source + "/validation/rules", json={"kind": "min", "column": "qty", "value": 3}
        )
        self.assertEqual(rule.status_code, 201, rule.text)
        report = await self.client.post(source + "/validation/reports")
        self.assertEqual(report.status_code, 201, report.text)
        self.assertEqual(report.json()["counts"], {"duplicate": 2, "missing": 1, "min": 2})
        path = source + "/validation/reports/" + report.json()["id"] + "/invalid-records"
        self.assertEqual(len((await self.client.get(path)).json()), 3)
        self.assertEqual(
            (await self.client.get(path.replace(str(ws.id), str(other.id)))).status_code, 404
        )
        steps = [
            {"op": "filter", "column": "group", "equals": "A"},
            {"op": "fill", "column": "qty", "value": 1},
            {"op": "deduplicate"},
            {"op": "convert", "column": "qty", "kind": "number"},
            {"op": "rename", "column": "price", "new_name": "unit"},
            {"op": "remove", "column": "note"},
            {
                "op": "calculate",
                "left": "qty",
                "right": "unit",
                "operator": "multiply",
                "output": "cost",
            },
            {
                "op": "aggregate",
                "group_by": "group",
                "column": "cost",
                "function": "sum",
                "output": "total",
            },
        ]
        job = await self.client.post(
            source + "/transformations", json={"name": "Summary", "steps": steps}
        )
        self.assertEqual(job.status_code, 201, job.text)
        out = root + "/" + job.json()["output_dataset_id"]
        records = (await self.client.get(out + "/preview")).json()
        self.assertEqual([r["data"] for r in records], [{"group": "A", "total": 9}])
        for op, expected in [
            ({"op": "merge", "other_dataset_id": job.json()["output_dataset_id"]}, 2),
            (
                {
                    "op": "join",
                    "other_dataset_id": upload.json()["dataset_id"],
                    "left_key": "group",
                    "right_key": "group",
                },
                3,
            ),
        ]:
            derived = await self.client.post(
                out + "/transformations", json={"name": "Combined", "steps": [op]}
            )
            self.assertEqual(derived.status_code, 201, derived.text)
            self.assertEqual(
                len(
                    (
                        await self.client.get(
                            root + "/" + derived.json()["output_dataset_id"] + "/preview"
                        )
                    ).json()
                ),
                expected,
            )
        failed = await self.client.post(
            source + "/transformations",
            json={
                "name": "Bad",
                "steps": [steps[0], {"op": "convert", "column": "group", "kind": "integer"}],
            },
        )
        self.assertEqual(failed.status_code, 422)
        self.assertEqual(len((await self.client.get(source + "/transformations")).json()), 1)
        self.assertEqual(len((await self.client.get(source + "/preview")).json()), 4)
        published = await asyncio.gather(*(self.client.post(out + "/snapshots") for _ in range(2)))
        self.assertEqual(sorted(r.json()["version"] for r in published), [1, 2])
        edited = await self.client.patch(
            out + "/records/" + records[0]["id"], json={"data": {"total": 12}}
        )
        self.assertEqual(edited.status_code, 200, edited.text)
        self.assertEqual(
            (await self.client.get(out + "/snapshots/1")).json()["records"][0]["data"]["total"], 9
        )
        other_dataset = await self.client.post(
            root.replace(str(ws.id), str(other.id)), json={"name": "Private"}
        )
        denied = await self.client.post(
            out + "/transformations",
            json={
                "name": "Forbidden",
                "steps": [{"op": "merge", "other_dataset_id": other_dataset.json()["id"]}],
            },
        )
        self.assertEqual(denied.status_code, 404)
        archived = await self.client.post(f"/api/v1/workspaces/{ws.id}/archive")
        self.assertEqual(archived.status_code, 204)
        self.assertEqual((await self.client.post(out + "/snapshots")).status_code, 403)
        self.assertEqual((await self.client.get(out + "/snapshots/1")).status_code, 200)

    async def test_background_jobs_and_versions(self):
        import os
        from contextlib import nullcontext

        from app.models import Transformation, Upload
        from app.services import jobs

        uid = await self.register()
        self.client.headers.update(await self.login(self.client))
        async with self.sessions.begin() as db:
            org = await create_organization(db, uid, "Jobs", self.key)
            self.org_ids.append(org.id)
            ws = await create_workspace(db, uid, org.id, "Processing", "main")
        root = f"/api/v1/workspaces/{ws.id}"
        live = os.environ.get("TEST_LIVE_CELERY") == "1"

        async def finished(response):
            self.assertEqual(response.status_code, 202, response.text)
            jid = response.json()["id"]
            if not live:
                await jobs.execute_job(jid)
            for _ in range(100):
                status = (await self.client.get(root + "/jobs/" + jid)).json()
                if status["status"] in ("failed", "succeeded"):
                    break
                await asyncio.sleep(0.1)
            self.assertEqual(status["status"], "succeeded", status)
            self.assertEqual(status["progress"], 100)
            await jobs.execute_job(jid)
            logs = (await self.client.get(root + "/jobs/" + jid + "/logs")).json()
            self.assertEqual(sum(l["message"] == "Completed" for l in logs), 1)
            return UUID(status["result_id"])

        with nullcontext() if live else patch.object(jobs, "dispatch", AsyncMock()):
            upload_id = await finished(
                await self.client.post(
                    root + "/jobs/imports",
                    data={"name": "Example"},
                    files={"file": ("example.csv", b"name,value\nsample,5\n")},
                )
            )
            async with self.sessions() as db:
                dataset_id = (await db.get(Upload, upload_id)).dataset_id
            dataset = root + "/datasets/" + str(dataset_id)
            await finished(
                await self.client.post(
                    root + "/jobs/validation", json={"dataset_id": str(dataset_id)}
                )
            )
            tid = await finished(
                await self.client.post(
                    root + "/jobs/transform",
                    json={
                        "dataset_id": str(dataset_id),
                        "pipeline": {
                            "name": "Derived",
                            "steps": [{"op": "rename", "column": "name", "new_name": "label"}],
                        },
                    },
                )
            )
        async with self.sessions() as db:
            derived = (await db.get(Transformation, tid)).output_dataset_id
        edges = (await self.client.get(root + f"/datasets/{derived}/lineage")).json()
        self.assertEqual(edges[0]["source_id"], str(dataset_id))
        self.assertEqual((await self.client.post(dataset + "/versions")).status_code, 201)
        self.assertEqual((await self.client.get(dataset + "/state")).json()["state"], "published")
        row = (await self.client.get(dataset + "/preview")).json()[0]
        await self.client.patch(dataset + "/records/" + row["id"], json={"data": {"value": 10}})
        self.assertEqual((await self.client.get(dataset + "/state")).json()["state"], "draft")
        await self.client.post(dataset + "/versions")
        compared = await self.client.get(dataset + "/versions/compare?before=1&after=2")
        self.assertEqual(compared.json()["modified"], [row["id"]])
        self.assertEqual((await self.client.post(dataset + "/versions/1/restore")).status_code, 204)
        self.assertEqual((await self.client.get(dataset + "/preview")).json(), [row])
        changes = (await self.client.get(dataset + "/changes")).json()
        self.assertIn("restore.v1", [x["action"] for x in changes])
        with patch.object(jobs, "dispatch", AsyncMock()):
            queued = await self.client.post(
                root + "/jobs/validation", json={"dataset_id": str(dataset_id)}
            )
            jid = queued.json()["id"]
            self.assertEqual(
                (await self.client.post(root + "/jobs/" + jid + "/cancel")).json()["status"],
                "cancelled",
            )
            await jobs.execute_job(jid)
            self.assertIsNone((await self.client.get(root + "/jobs/" + jid)).json()["result_id"])
            bad = await self.client.post(
                root + "/jobs/imports", data={"name": "Bad"}, files={"file": ("bad.csv", b"a,a\n")}
            )
            await jobs.execute_job(bad.json()["id"])
            self.assertEqual(
                (await self.client.get(root + "/jobs/" + bad.json()["id"])).json()["status"],
                "failed",
            )

    async def test_job_recovery_and_inflight_cancel(self):
        from app.models import Job
        from app.services import job_recovery, jobs

        uid = await self.register()
        self.client.headers.update(await self.login(self.client))
        async with self.sessions.begin() as db:
            org = await create_organization(db, uid, "Recovery", self.key)
            self.org_ids.append(org.id)
            ws = await create_workspace(db, uid, org.id, "Processing", "main")
        root = f"/api/v1/workspaces/{ws.id}/jobs"

        async def submit():
            with patch.object(jobs, "dispatch", AsyncMock()):
                r = await self.client.post(
                    root + "/imports", data={"name": "File"}, files={"file": ("x.csv", b"a\n1\n")}
                )
            self.assertEqual(r.status_code, 202, r.text)
            return r.json()["id"]

        interrupted = await submit()
        async with self.sessions.begin() as db:
            item = await db.get(Job, UUID(interrupted))
            item.status = "running"
            item.attempt = 1

        async def redeliver(jid, kind):
            await jobs.execute_job(str(jid))

        with patch.object(job_recovery, "dispatch", redeliver):
            await job_recovery.recover()
        state = (await self.client.get(root + "/" + interrupted)).json()
        self.assertEqual((state["attempt"], state["status"]), (2, "succeeded"))
        jid = await submit()
        processed = asyncio.Event()
        resume = asyncio.Event()
        original = jobs.HANDLERS["file"]

        async def pause(db, job, checkpoint):
            result = await original(db, job, checkpoint)
            processed.set()
            await resume.wait()
            return result

        with patch.dict(jobs.HANDLERS, {"file": pause}):
            task = asyncio.create_task(jobs.execute_job(jid))
            try:
                await asyncio.wait_for(processed.wait(), 10)
                res = await self.client.post(root + "/" + jid + "/cancel")
                self.assertEqual(res.status_code, 200, res.text)
            finally:
                resume.set()
                await task
        self.assertEqual((await self.client.get(root + "/" + jid)).json()["status"], "cancelled")
        history = await self.client.get(f"/api/v1/workspaces/{ws.id}/datasets/uploads")
        self.assertEqual(len(history.json()), 1)
        import json

        from pydantic import SecretStr

        sources = {
            str(ws.id): {
                "versions": {
                    "type": "postgres",
                    "dsn": settings.database_url.set(drivername="postgresql").render_as_string(
                        hide_password=False
                    ),
                    "table": "alembic_version",
                }
            }
        }
        base = f"/api/v1/workspaces/{ws.id}/connectors"
        with (
            patch.object(settings, "ingestion_connectors", SecretStr(json.dumps(sources))),
            patch.object(jobs, "dispatch", AsyncMock()),
        ):
            created = await self.client.post(base, json={"name": "DB", "source": "versions"})
            self.assertEqual(created.status_code, 201, created.text)
            cid = created.json()["id"]
            queued = await self.client.post(root + "/connectors", json={"connector_id": cid})
            await jobs.execute_job(queued.json()["id"])
            status = (await self.client.get(root + "/" + queued.json()["id"])).json()
            self.assertEqual(status["status"], "succeeded")
            self.assertEqual((await self.client.delete(base + "/" + cid)).status_code, 204)

    async def test_supplier_catalogue_review(self):
        from app.services.memberships import grant_workspace_membership

        admin = await self.register()
        editor = await self.register("editor")
        viewer = await self.register("viewer")
        admin_auth = await self.login(self.client)
        edit_auth = await self.login(await self.device(), "editor")
        read_auth = await self.login(await self.device(), "viewer")
        async with self.sessions.begin() as db:
            org = await create_organization(db, admin, "Supplier", self.key)
            self.org_ids.append(org.id)
            ws = await create_workspace(db, admin, org.id, "Catalogue", "catalogue")
            for user, role in [(editor, WorkspaceRole.EDITOR), (viewer, WorkspaceRole.VIEWER)]:
                await grant_organization_membership(
                    db, admin, org.id, user, OrganizationRole.MEMBER
                )
                await grant_workspace_membership(db, admin, ws.id, user, role)

        root = f"/api/v1/workspaces/{ws.id}/datasets"
        for count in (25, 50):
            rows = ["product_id,product,price", "00123,Mouse,500", "00124,Cable,"]
            rows.extend(f"{125 + i:05d},Accessory {i},100" for i in range(count - 2))
            upload = await self.client.post(
                root + "/uploads",
                headers=admin_auth,
                data={"name": f"Catalogue {count}", "identifier": "product_id"},
                files={
                    "file": (
                        "Western-region_supplier-price-list_December-2026.csv",
                        "\n".join(rows).encode(),
                    )
                },
            )
            self.assertIn(upload.status_code, (200, 201), upload.text)
            ds = root + "/" + upload.json()["dataset_id"]
            records = (await self.client.get(ds + "/records?limit=100", headers=read_auth)).json()
            self.assertEqual(len(records), count)
            if count == 25:
                catalogue = ds
                mouse = next(row for row in records if row["data"]["product_id"] == "00123")

        self.assertEqual(
            (await self.client.post(catalogue + "/versions", headers=admin_auth)).status_code, 201
        )
        report = (
            await self.client.post(catalogue + "/validation/reports", headers=edit_auth)
        ).json()
        self.assertEqual(report["invalid"], 1)
        facets = await self.client.get(
            f"{catalogue}/validation/reports/{report['id']}/facets", headers=read_auth
        )
        self.assertEqual(
            facets.json(), [{"code": "missing", "column": "price", "rule_id": None, "rows": 1}]
        )
        invalid = await self.client.get(
            catalogue + "/records",
            params={"report_id": report["id"], "issue": "missing"},
            headers=read_auth,
        )
        self.assertEqual([r["data"]["product_id"] for r in invalid.json()], ["00124"])
        filtered = await self.client.get(
            catalogue + "/records",
            params={"field": "product_id", "equals": "00123"},
            headers=read_auth,
        )
        self.assertEqual(filtered.json(), [mouse])
        patch = {"data": {"price": 550}, "expected": mouse["data"]}
        row_url = catalogue + "/records/" + mouse["id"]
        self.assertEqual(
            (await self.client.patch(row_url, headers=read_auth, json=patch)).status_code, 403
        )
        self.assertEqual(
            (await self.client.patch(row_url, headers=edit_auth, json=patch)).status_code, 200
        )
        reviews = catalogue + "/reviews"
        own = (await self.client.post(reviews, headers=admin_auth)).json()
        decision = {"decision": "approve"}
        rejected = await self.client.post(
            reviews + "/" + own["id"] + "/decision", headers=admin_auth, json=decision
        )
        self.assertEqual(rejected.status_code, 403)
        submitted = await self.client.post(reviews, headers=edit_auth)
        self.assertEqual(submitted.status_code, 201)
        self.assertEqual(
            (await self.client.post(catalogue + "/versions", headers=admin_auth)).status_code, 409
        )
        approved = await self.client.post(
            reviews + "/" + submitted.json()["id"] + "/decision", headers=admin_auth, json=decision
        )
        self.assertEqual(approved.json()["version"], 2)
        for version, price in [(1, 500), (2, 550)]:
            snapshot = (
                await self.client.get(f"{catalogue}/versions/{version}", headers=read_auth)
            ).json()
            row = next(r for r in snapshot["records"] if r["id"] == mouse["id"])
            self.assertEqual(row["data"]["price"], price)

        issued = await self.client.post(
            catalogue + "/api-keys",
            headers=admin_auth,
            json={"name": "Sales", "scopes": ["records:read"]},
        )
        published = await self.client.get(
            f"/api/v1/published/datasets/{catalogue.split('/')[-1]}/records?limit=100",
            headers={"X-API-Key": issued.json()["key"]},
        )
        self.assertEqual(published.json()["version"], 2)
        self.assertEqual(
            next(r["data"]["price"] for r in published.json()["records"] if r["id"] == mouse["id"]),
            550,
        )

    async def test_review_to_external_integration(self):
        import csv
        import hmac
        import io
        import json
        from datetime import UTC, datetime

        from app.models import WebhookDelivery
        from app.services import webhooks
        from app.services.memberships import grant_workspace_membership
        from openpyxl import load_workbook
        from pydantic import SecretStr

        admin = await self.register()
        editor = await self.register("editor")
        admin_headers = await self.login(self.client)
        editor_headers = await self.login(await self.device(), "editor")
        async with self.sessions.begin() as db:
            org = await create_organization(db, admin, "Publication", self.key)
            self.org_ids.append(org.id)
            ws = await create_workspace(db, admin, org.id, "Review", "review")
            await grant_organization_membership(db, admin, org.id, editor, OrganizationRole.MEMBER)
            await grant_workspace_membership(db, admin, ws.id, editor, WorkspaceRole.EDITOR)
        root = f"/api/v1/workspaces/{ws.id}/datasets"
        uploaded = await self.client.post(
            root + "/uploads",
            headers=admin_headers,
            data={"name": "Public"},
            files={"file": ("input.csv", b"value\n=example\n")},
        )
        did = uploaded.json()["dataset_id"]
        ds = root + "/" + did
        external = "/api/v1/published/datasets/" + did
        configs = SecretStr(
            json.dumps(
                {str(ws.id): {"app": {"url": "https://example.com/event", "secret": "z" * 32}}}
            )
        )
        with patch.object(settings, "webhook_destinations", configs):
            self.assertEqual(
                (
                    await self.client.post(
                        ds + "/webhooks", headers=admin_headers, json={"destination": "app"}
                    )
                ).status_code,
                201,
            )
        submitted = await self.client.post(ds + "/reviews", headers=editor_headers)
        self.assertEqual(submitted.status_code, 201, submitted.text)
        rid = submitted.json()["id"]
        self.assertEqual(
            (await self.client.post(ds + "/versions", headers=admin_headers)).status_code, 409
        )
        self.assertEqual(
            (await self.client.post(ds + "/snapshots", headers=admin_headers)).status_code, 409
        )
        detail = (await self.client.get(ds + "/reviews/" + rid, headers=admin_headers)).json()
        row = detail["records"][0]
        patch_url = ds + "/records/" + row["id"]
        await self.client.patch(
            patch_url, headers=editor_headers, json={"data": {"value": "=updated"}}
        )
        self.assertEqual(
            (
                await self.client.post(
                    ds + "/reviews/" + rid + "/decision",
                    headers=admin_headers,
                    json={"decision": "approve"},
                )
            ).status_code,
            409,
        )
        rid = (await self.client.post(ds + "/reviews", headers=editor_headers)).json()["id"]
        approved = await self.client.post(
            ds + "/reviews/" + rid + "/decision",
            headers=admin_headers,
            json={"decision": "approve"},
        )
        self.assertEqual(approved.json()["version"], 1)
        await self.client.patch(
            patch_url, headers=editor_headers, json={"data": {"value": "unpublished"}}
        )
        issued = await self.client.post(
            ds + "/api-keys",
            headers=admin_headers,
            json={"name": "Client", "scopes": ["records:read", "exports:read"]},
        )
        self.assertEqual(issued.status_code, 201, issued.text)
        key = {"X-API-Key": issued.json()["key"]}
        self.assertNotIn(
            key["X-API-Key"], (await self.client.get(ds + "/api-keys", headers=admin_headers)).text
        )
        uri = external + "/records"
        self.assertEqual((await self.client.get(uri)).status_code, 401)
        self.assertEqual(
            (await self.client.get(uri.replace(did, str(uuid4())), headers=key)).status_code, 401
        )
        for _ in range(2):
            response = await self.client.get(uri, headers=key)
            self.assertEqual(response.json()["records"][0]["data"]["value"], "=updated")
        array = await self.client.get(external + "/export?format=json", headers=key)
        self.assertEqual(array.json(), [{"value": "=updated"}])
        csv_data = await self.client.get(external + "/export?format=csv", headers=key)
        self.assertEqual(
            list(csv.reader(io.StringIO(csv_data.content.decode("utf-8-sig"))))[1], ["'=updated"]
        )
        excel = await self.client.get(ds + "/versions/1/export?format=xlsx", headers=admin_headers)
        workbook = load_workbook(io.BytesIO(excel.content))
        self.assertEqual(
            (workbook.active["A2"].data_type, workbook.active["A2"].value), ("s", "=updated")
        )
        workbook.close()
        readonly = await self.client.post(
            ds + "/api-keys",
            headers=admin_headers,
            json={"name": "Reader", "scopes": ["records:read"]},
        )
        self.assertEqual(
            (
                await self.client.get(
                    external + "/export?format=json", headers={"X-API-Key": readonly.json()["key"]}
                )
            ).status_code,
            403,
        )
        await self.client.delete(ds + "/api-keys/" + issued.json()["id"], headers=admin_headers)
        self.assertEqual((await self.client.get(uri, headers=key)).status_code, 401)
        with (
            patch.object(settings, "webhook_destinations", configs),
            patch("app.services.webhooks.HTTPSConnection") as transport,
        ):
            connection = transport.return_value
            connection.getresponse.return_value.status = 503
            async with self.sessions.begin() as db:
                self.assertTrue(await webhooks.deliver_one(db))
            log = (await self.client.get(ds + "/webhook-deliveries", headers=admin_headers)).json()[
                0
            ]
            self.assertEqual(
                (log["attempts"], log["status"], log["http_status"]), (1, "pending", 503)
            )
            async with self.sessions.begin() as db:
                delivery = await db.get(WebhookDelivery, UUID(log["id"]))
                delivery.next_attempt = datetime.now(UTC)
            connection.getresponse.return_value.status = 204
            async with self.sessions.begin() as db:
                self.assertTrue(await webhooks.deliver_one(db))
            sent = connection.request.call_args.kwargs
            headers = sent["headers"]
            self.assertEqual(headers["Idempotency-Key"], log["event_id"])
            expected = hmac.new(
                b"z" * 32, headers["X-DataForge-Timestamp"].encode() + b"." + sent["body"], "sha256"
            ).hexdigest()
            self.assertEqual(headers["X-DataForge-Signature"], "sha256=" + expected)
            self.assertEqual(json.loads(sent["body"])["version"], 1)
            log = (await self.client.get(ds + "/webhook-deliveries", headers=admin_headers)).json()[
                0
            ]
            self.assertEqual((log["attempts"], log["status"]), (2, "delivered"))

    async def test_pipeline_automation_and_monitoring(self):
        from datetime import UTC, datetime, timedelta

        from app.models import Schedule
        from app.services import jobs, scheduler

        uid = await self.register()
        self.client.headers.update(await self.login(self.client))
        async with self.sessions.begin() as db:
            org = await create_organization(db, uid, "Automation", self.key)
            self.org_ids.append(org.id)
            ws = await create_workspace(db, uid, org.id, "Main", "main")
            other = await create_workspace(db, uid, org.id, "Other", "other")
        root = f"/api/v1/workspaces/{ws.id}"
        api = root + "/pipelines"
        ds = (
            await self.client.post(
                root + "/datasets/uploads",
                data={"name": "Sales"},
                files={"file": ("sales.csv", b"x\n1\n1\n")},
            )
        ).json()["dataset_id"]
        nodes = [
            {"key": "review", "operation": {"kind": "review", "source": "clean"}},
            {"key": "check", "operation": {"kind": "validate", "source": "input"}},
            {"key": "input", "operation": {"kind": "dataset", "dataset_id": ds}},
            {
                "key": "clean",
                "requires": ["check"],
                "operation": {
                    "kind": "transform",
                    "source": "input",
                    "pipeline": {"name": "Summary", "steps": [{"op": "deduplicate"}]},
                },
            },
        ]
        data = {"name": "Weekly sales", "steps": nodes, "max_attempts": 2}
        cycle = {**data, "steps": [{**nodes[0], "requires": ["review"]}, *nodes[1:]]}
        self.assertEqual((await self.client.post(api, json=cycle)).status_code, 422)
        saved = await self.client.post(api, json=data)
        self.assertEqual(saved.status_code, 201, saved.text)
        pid = saved.json()["id"]
        path = api + "/" + pid
        self.assertEqual(
            (await self.client.get(path.replace(str(ws.id), str(other.id)))).status_code, 404
        )

        async def manual():
            with patch.object(jobs, "dispatch", AsyncMock()):
                r = await self.client.post(path + "/runs")
            self.assertEqual(r.status_code, 202, r.text)
            return r.json()["job_id"]

        jid = await manual()
        await jobs.execute_job(jid)
        blocked = (await self.client.get(path + "/runs")).json()[0]
        self.assertEqual(blocked["status"], "blocked", blocked)
        self.assertEqual(blocked["outputs"]["review"]["status"], "skipped")
        alerts = (await self.client.get(root + "/notifications?unread=true")).json()
        self.assertTrue(
            {"quality.invalid", "pipeline.blocked", "job.succeeded"} <= {n["kind"] for n in alerts}
        )
        alert = next(n for n in alerts if n["kind"] == "pipeline.blocked")
        inspected = await self.client.get(api + "/runs/" + alert["resource_id"])
        self.assertEqual(inspected.status_code, 200, inspected.text)
        self.assertEqual(inspected.json()["attention_step"], "check")
        self.assertEqual(inspected.json()["affected_dataset_id"], ds)
        self.assertEqual(inspected.json()["pipeline_id"], pid)
        read = await self.client.post(root + "/notifications/" + alerts[0]["id"] + "/read")
        self.assertTrue(read.json()["is_read"])
        nodes[1]["operation"]["stop_on_invalid"] = False
        self.assertEqual((await self.client.put(path, json=data)).status_code, 200)
        scheduled = await self.client.put(path + "/schedule", json={"weekday": 0, "hour": 9})
        self.assertEqual(scheduled.status_code, 200, scheduled.text)
        async with self.sessions.begin() as db:
            schedule = await db.scalar(select(Schedule).where(Schedule.pipeline_id == UUID(pid)))
            schedule.due_at = datetime.now(UTC) - timedelta(seconds=1)

        async def tick():
            async with self.sessions.begin() as db:
                return await scheduler.tick_one(db, datetime.now(UTC))

        due = [x for x in await asyncio.gather(tick(), tick()) if x]
        self.assertEqual(len(due), 1)
        await jobs.execute_job(str(due[0]))
        scheduled = (await self.client.get(path + "/runs")).json()[0]
        self.assertEqual(scheduled["trigger"], "scheduled")
        self.assertEqual(scheduled["outputs"]["review"]["status"], "ok", scheduled)
        jid = await manual()
        with patch.dict(jobs.HANDLERS, {"pipeline": AsyncMock(side_effect=TimeoutError())}):
            await jobs.execute_job(jid)
            self.assertEqual(
                (await self.client.get(root + "/jobs/" + jid)).json()["status"], "queued"
            )
            await jobs.execute_job(jid)
            self.assertEqual(
                (await self.client.get(root + "/jobs/" + jid)).json()["status"], "failed"
            )
        kinds = [n["kind"] for n in (await self.client.get(root + "/notifications")).json()]
        self.assertIn("pipeline.failed", kinds)
        counts = (await self.client.get(root + "/statistics")).json()
        self.assertEqual(counts["pipeline.runs"], 3)
        self.assertEqual(counts["ingest.rows"], 2)
        actions = [a["action"] for a in (await self.client.get(root + "/audit")).json()]
        self.assertIn("pipeline.scheduled", actions)
        self.assertIn("pipeline.failed", actions)

    async def test_studio_onboarding_permissions_preview_and_conflicts(self):
        await self.register()
        self.client.headers.update(await self.login(self.client))
        path = "/api/v1/users/me/onboarding"
        first, replay = await asyncio.gather(
            *[
                self.client.post(
                    path, json={"mode": "business", "organization": "Ops", "workspace": "Main"}
                )
                for _ in range(2)
            ]
        )
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json(), replay.json())
        wid = first.json()["workspace_id"]
        root = "/api/v1/workspaces/" + wid
        org = (await self.client.get(root)).json()["organization_id"]
        self.org_ids.append(UUID(org))
        self.assertIn("dataset:publish", (await self.client.get(root + "/permissions")).json())
        self.assertIn(
            "workspace:create",
            (await self.client.get("/api/v1/organizations/" + org + "/permissions")).json(),
        )
        preferences = "/api/v1/users/me/preferences"
        self.assertEqual((await self.client.get(preferences)).json()["mode"], "business")
        self.assertEqual(
            (await self.client.put(preferences, json={"theme": "dark", "mode": "business"})).json()[
                "theme"
            ],
            "dark",
        )
        ds = (
            await self.client.post(
                root + "/datasets/uploads",
                data={"name": "Stock"},
                files={"file": ("stock.csv", b"x\n1\n1\n")},
            )
        ).json()["dataset_id"]
        base = root + "/datasets/" + ds
        preview = await self.client.post(
            base + "/transformations/preview",
            json={"name": "Copy", "steps": [{"op": "deduplicate"}]},
        )
        self.assertEqual(preview.json()["total"], 1)
        self.assertEqual((await self.client.get(root + "/overview")).json()["datasets"], 1)
        self.assertEqual(
            (await self.client.get(base + "/statistics")).json(), {"records": 2, "columns": 1}
        )
        row = (await self.client.get(base + "/records")).json()[0]
        url = base + "/records/" + row["id"]
        update = {"data": {"x": 2}, "expected": row["data"]}
        self.assertEqual((await self.client.patch(url, json=update)).status_code, 200)
        self.assertEqual((await self.client.patch(url, json=update)).status_code, 409)
        self.assertEqual((await self.client.get(root + "/search?q=Stock")).json()[0]["id"], ds)
        rename = {"name": "Warehouse", "expected_name": "Stock"}
        self.assertEqual((await self.client.patch(base, json=rename)).status_code, 200)
        self.assertEqual((await self.client.patch(base, json=rename)).status_code, 409)
        stranger = await self.device()
        await self.register("other")
        stranger.headers.update(await self.login(stranger, "other"))
        for route in [
            root + "/overview",
            root + "/permissions",
            root + "/search?q=Stock",
            base + "/statistics",
        ]:
            self.assertEqual((await stranger.get(route)).status_code, 403)

    async def test_studio_library_bulk_restore_and_worksheet_preview(self):
        from io import BytesIO

        from openpyxl import Workbook

        await self.register()
        self.client.headers.update(await self.login(self.client))
        wid = (
            await self.client.post("/api/v1/users/me/onboarding", json={"mode": "personal"})
        ).json()["workspace_id"]
        root = "/api/v1/workspaces/" + wid
        self.org_ids.append(UUID((await self.client.get(root)).json()["organization_id"]))
        book = Workbook()
        book.active.append(["ignored"])
        sheet = book.create_sheet("Stock")
        for values in [["product", "quantity"], ["A", 1], ["B", 2]]:
            sheet.append(values)
        output = BytesIO()
        book.save(output)
        file = {"file": ("stock.xlsx", output.getvalue())}
        preview = await self.client.post(
            root + "/datasets/upload-preview", data={"sheet": "Stock"}, files=file
        )
        self.assertEqual(preview.json()["sheets"], ["Sheet", "Stock"])
        self.assertEqual(preview.json()["total"], 2)
        ds = (
            await self.client.post(
                root + "/datasets/uploads", data={"name": "Stock", "sheet": "Stock"}, files=file
            )
        ).json()["dataset_id"]
        base = root + "/datasets/" + ds
        for suffix in ["visit", "favorite"]:
            self.assertEqual((await self.client.put(base + "/" + suffix)).status_code, 204)
        self.assertEqual((await self.client.get(root + "/library/favorites")).json()[0]["id"], ds)
        self.assertEqual(
            (await self.client.put(base + "/tags", json={"name": "inventory"})).status_code, 204
        )
        self.assertEqual((await self.client.get(base + "/tags")).json(), ["inventory"])
        view = await self.client.post(base + "/views", json={"name": "Products", "sort": "product"})
        self.assertEqual(view.status_code, 201, view.text)
        self.assertEqual((await self.client.get(base + "/views")).json()[0]["name"], "Products")
        rows = (await self.client.get(base + "/records")).json()
        changes = [{"id": r["id"], "expected": r["data"]} for r in rows]
        batch = base + "/record-batch"
        stale = [changes[0], {**changes[1], "expected": {}}]
        self.assertEqual(
            (
                await self.client.post(batch, json={"action": "delete", "records": stale})
            ).status_code,
            409,
        )
        self.assertEqual(len((await self.client.get(base + "/records")).json()), 2)
        self.assertEqual(
            (
                await self.client.post(batch, json={"action": "delete", "records": changes})
            ).status_code,
            204,
        )
        trash = (await self.client.get(base + "/record-trash")).json()
        self.assertEqual(len(trash), 2)
        recovered = await self.client.post(base + "/record-trash/" + trash[0]["id"] + "/restore")
        self.assertEqual(recovered.json()["data"], trash[0]["data"])
        self.assertEqual(
            (await self.client.get(base + "/draft/export?format=json")).json(), [trash[0]["data"]]
        )
        self.assertEqual(
            (await self.client.post(base + "/duplicate", json={"name": "Copy"})).status_code, 201
        )
        self.assertEqual(
            (await self.client.put("/api/v1/users/me/muted-alerts", json=["job"])).status_code, 204
        )
        self.assertEqual((await self.client.get("/api/v1/users/me/muted-alerts")).json(), ["job"])
