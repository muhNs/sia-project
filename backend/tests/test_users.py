import asyncio
from dataclasses import dataclass
from http.cookies import SimpleCookie
import json
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from tests.branch_fixtures import create_sqlite_schema

from app.core.config import get_settings
from app.core.security import hash_password, verify_password
from app.database.models.auth_session import AuthSession
from app.database.models.enums import UserRole
from app.database.models.user import User
from app.database.session import get_db
from app.main import app
from app.services.auth import service as auth_service
from app.services.users import service as user_service
from app.services.users.schemas import UserStatus, UserStatusUpdate

ORIGIN = get_settings().cors_origins[0]
PASSWORD = "Correct-password-1"
NEW_PASSWORD = " Bunga tumbuh di taman 東京 "
MUTATION_HEADERS = {
    "content-type": "application/json",
    "origin": ORIGIN,
    "x-requested-with": "XMLHttpRequest",
}


@dataclass
class AsgiResponse:
    status_code: int
    headers: list[tuple[str, str]]
    body: bytes

    def json(self) -> object:
        return json.loads(self.body)

    def cookies(self) -> dict[str, str]:
        values: dict[str, str] = {}
        for name, value in self.headers:
            if name == "set-cookie":
                parsed = SimpleCookie()
                parsed.load(value)
                values.update({key: morsel.value for key, morsel in parsed.items()})
        return values


async def request(
    method: str,
    url: str,
    *,
    body: dict[str, object] | list[object] | bytes | None = None,
    cookies: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
    client_ip: str = "198.51.100.20",
) -> AsgiResponse:
    parsed_url = urlsplit(url)
    raw_body = body if isinstance(body, bytes) else b"" if body is None else json.dumps(body).encode()
    raw_headers = [
        (name.lower().encode(), value.encode())
        for name, value in (headers or {}).items()
    ]
    if cookies:
        cookie_value = "; ".join(f"{key}={value}" for key, value in cookies.items())
        raw_headers.append((b"cookie", cookie_value.encode()))

    messages: list[dict[str, object]] = []
    request_sent = False

    async def receive() -> dict[str, object]:
        nonlocal request_sent
        if not request_sent:
            request_sent = True
            return {"type": "http.request", "body": raw_body, "more_body": False}
        await asyncio.sleep(0)
        return {"type": "http.disconnect"}

    async def send(message: dict[str, object]) -> None:
        messages.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": parsed_url.path,
        "raw_path": parsed_url.path.encode(),
        "query_string": parsed_url.query.encode(),
        "root_path": "",
        "headers": raw_headers,
        "client": (client_ip, 43210),
        "server": ("testserver", 80),
        "state": {},
    }
    await app(scope, receive, send)
    start = next(message for message in messages if message["type"] == "http.response.start")
    response_body = b"".join(
        message.get("body", b"")
        for message in messages
        if message["type"] == "http.response.body"
    )
    response_headers = [
        (name.decode(), value.decode())
        for name, value in start.get("headers", [])
    ]
    return AsgiResponse(int(start["status"]), response_headers, response_body)


class UserApiTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        create_sqlite_schema(cls.engine)

        def isolated_db():
            with Session(cls.engine, autoflush=False, expire_on_commit=False) as db:
                yield db

        cls.password_hash = hash_password(PASSWORD)
        app.dependency_overrides[get_db] = isolated_db

    @classmethod
    def tearDownClass(cls) -> None:
        app.dependency_overrides.pop(get_db, None)
        cls.engine.dispose()

    def setUp(self) -> None:
        with self.engine.begin() as connection:
            connection.exec_driver_sql("DELETE FROM auth_sessions")
            connection.exec_driver_sql("DELETE FROM users")
        with Session(self.engine, expire_on_commit=False) as db:
            db.add_all(
                [
                    User(id=1, nama="Admin Utama", email="admin@example.com", password_hash=self.password_hash, role=UserRole.ADMIN, status=True),
                    User(id=2, nama="Accountant Lain", email="other@example.com", password_hash=self.password_hash, role=UserRole.ACCOUNTANT, branch_id=1, status=True),
                    User(id=3, nama="Accountant Aktif", email="accountant@example.com", password_hash=self.password_hash, role=UserRole.ACCOUNTANT, branch_id=1, status=True),
                    User(id=4, nama="Accountant Nonaktif", email="inactive@example.com", password_hash=self.password_hash, role=UserRole.ACCOUNTANT, branch_id=1, status=False),
                    User(id=5, nama="Alpha User", email="alpha@example.com", password_hash=self.password_hash, role=UserRole.ACCOUNTANT, branch_id=1, status=True),
                    User(id=6, nama="Beta User", email="beta@example.com", password_hash=self.password_hash, role=UserRole.ACCOUNTANT, branch_id=1, status=True),
                ]
            )
            db.commit()
        with auth_service._attempts_lock:
            auth_service._attempts.clear()

    async def login(self, email: str, password: str = PASSWORD) -> dict[str, str]:
        response = await request(
            "POST",
            "/api/v1/auth/login",
            body={"email": email, "password": password},
            headers=MUTATION_HEADERS,
        )
        self.assertEqual(response.status_code, 200)
        return response.cookies()

    async def test_requires_admin_session(self) -> None:
        no_session = await request("GET", "/api/v1/users")
        self.assertEqual(no_session.status_code, 401)

        accountant_cookies = await self.login("accountant@example.com")
        denied = await request("GET", "/api/v1/users", cookies=accountant_cookies)
        self.assertEqual(denied.status_code, 403)

        admin_cookies = await self.login("admin@example.com")
        allowed = await request("GET", "/api/v1/users", cookies=admin_cookies)
        self.assertEqual(allowed.status_code, 200)
        first_user = allowed.json()["items"][0]
        self.assertEqual(
            set(first_user),
            {"id", "name", "email", "role", "status", "createdAt", "updatedAt", "branchId", "branch"},
        )

    async def test_search_filter_and_effective_pagination(self) -> None:
        cookies = await self.login("admin@example.com")
        filtered = await request(
            "GET",
            "/api/v1/users?search=alpha&role=ACCOUNTANT&status=ACTIVE&page=99&pageSize=1",
            cookies=cookies,
        )
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual(
            filtered.json(),
            {
                "items": [filtered.json()["items"][0]],
                "total": 1,
                "page": 1,
                "pageSize": 1,
                "totalPages": 1,
            },
        )
        self.assertEqual(filtered.json()["items"][0]["id"], 5)

        last_page = await request(
            "GET",
            "/api/v1/users?role=ALL&status=ALL&page=99&pageSize=2",
            cookies=cookies,
        )
        self.assertEqual(last_page.status_code, 200)
        self.assertEqual(last_page.json()["page"], 3)
        self.assertEqual(last_page.json()["totalPages"], 3)
        self.assertEqual([item["id"] for item in last_page.json()["items"]], [5, 6])

        empty = await request(
            "GET",
            "/api/v1/users?search=tidak-ada&page=9&pageSize=10",
            cookies=cookies,
        )
        self.assertEqual(empty.status_code, 200)
        self.assertEqual(empty.json()["total"], 0)
        self.assertEqual(empty.json()["page"], 1)
        self.assertEqual(empty.json()["totalPages"], 1)
        self.assertEqual(empty.json()["items"], [])

    async def test_create_detail_validation_and_duplicate_email(self) -> None:
        cookies = await self.login("admin@example.com")
        visible_password = "abc"
        invalid = await request(
            "POST",
            "/api/v1/users",
            body={
                "name": "Pengguna Baru",
                "email": "new@example.com",
                "password": visible_password,
                "role": "ACCOUNTANT", "branchId": 1,
            },
            cookies=cookies,
            headers=MUTATION_HEADERS,
        )
        self.assertEqual(invalid.status_code, 422)
        self.assertNotIn(visible_password, invalid.body.decode())

        missing_csrf = await request(
            "POST",
            "/api/v1/users",
            body={
                "name": "Pengguna Baru",
                "email": "new@example.com",
                "password": "Long-enough-password-1",
                "role": "ACCOUNTANT", "branchId": 1,
            },
            cookies=cookies,
            headers={"content-type": "application/json"},
        )
        self.assertEqual(missing_csrf.status_code, 403)

        created = await request(
            "POST",
            "/api/v1/users",
            body={
                "name": "  Pengguna Baru  ",
                "email": " NEW@EXAMPLE.COM ",
                "password": "Long-enough-password-1",
                "role": "ACCOUNTANT", "branchId": 1,
            },
            cookies=cookies,
            headers=MUTATION_HEADERS,
        )
        self.assertEqual(created.status_code, 201)
        created_user = created.json()
        self.assertEqual(created_user["name"], "Pengguna Baru")
        self.assertEqual(created_user["email"], "new@example.com")
        self.assertEqual(created_user["status"], "ACTIVE")
        self.assertNotIn("password", created_user)
        self.assertNotIn("password_hash", created_user)

        detail = await request(
            "GET",
            f"/api/v1/users/{created_user['id']}",
            cookies=cookies,
        )
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json(), created_user)

        duplicate = await request(
            "POST",
            "/api/v1/users",
            body={
                "name": "Duplikat",
                "email": "NEW@example.com",
                "password": "Long-enough-password-2",
                "role": "ACCOUNTANT", "branchId": 1,
            },
            cookies=cookies,
            headers=MUTATION_HEADERS,
        )
        self.assertEqual(duplicate.status_code, 409)

        with patch("app.services.users.service._ensure_email_available"):
            concurrent_duplicate = await request(
                "POST",
                "/api/v1/users",
                body={
                    "name": "Concurrent Duplikat",
                    "email": "new@example.com",
                    "password": "Long-enough-password-3",
                    "role": "ACCOUNTANT", "branchId": 1,
                },
                cookies=cookies,
                headers=MUTATION_HEADERS,
            )
        self.assertEqual(concurrent_duplicate.status_code, 409)

    async def test_update_protection_and_session_revocation(self) -> None:
        target_cookies = await self.login("accountant@example.com")
        admin_cookies = await self.login("admin@example.com")

        updated = await request(
            "PUT",
            "/api/v1/users/3",
            body={
                "name": "Accountant Diperbarui",
                "email": "updated@example.com",
                "role": "ACCOUNTANT", "branchId": 1,
                "status": "ACTIVE",
            },
            cookies=admin_cookies,
            headers=MUTATION_HEADERS,
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["email"], "updated@example.com")
        with Session(self.engine) as db:
            sessions = db.scalars(
                select(AuthSession).where(AuthSession.user_id == 3)
            ).all()
            self.assertTrue(sessions)
            self.assertTrue(all(item.revoked_at is not None for item in sessions))

        revoked_session = await request(
            "GET",
            "/api/v1/auth/session",
            cookies=target_cookies,
        )
        self.assertEqual(revoked_session.status_code, 401)

        target_cookies = await self.login("updated@example.com")
        inactive = await request(
            "PATCH",
            "/api/v1/users/3/status",
            body={"status": "INACTIVE"},
            cookies=admin_cookies,
            headers=MUTATION_HEADERS,
        )
        self.assertEqual(inactive.status_code, 200)
        self.assertEqual(inactive.json()["status"], "INACTIVE")
        revoked_after_inactive = await request(
            "GET",
            "/api/v1/auth/session",
            cookies=target_cookies,
        )
        self.assertEqual(revoked_after_inactive.status_code, 401)

        self_demote = await request(
            "PUT",
            "/api/v1/users/1",
            body={
                "name": "Admin Utama",
                "email": "admin@example.com",
                "role": "ACCOUNTANT", "branchId": 1,
                "status": "ACTIVE",
            },
            cookies=admin_cookies,
            headers=MUTATION_HEADERS,
        )
        self.assertEqual(self_demote.status_code, 409)

        self_inactive = await request(
            "PATCH",
            "/api/v1/users/1/status",
            body={"status": "INACTIVE"},
            cookies=admin_cookies,
            headers=MUTATION_HEADERS,
        )
        self.assertEqual(self_inactive.status_code, 409)

        not_found = await request(
            "PATCH",
            "/api/v1/users/999/status",
            body={"status": "INACTIVE"},
            cookies=admin_cookies,
            headers=MUTATION_HEADERS,
        )
        self.assertEqual(not_found.status_code, 404)

    def test_sole_admin_is_preserved_by_service(self) -> None:
        with Session(self.engine, expire_on_commit=False) as db:
            with self.assertRaises(user_service.UserConflictError):
                user_service.update_user_status(
                    db,
                    1,
                    UserStatusUpdate(status=UserStatus.INACTIVE),
                    actor_id=999,
                )

    async def test_cannot_create_or_promote_admin_or_change_admin_identity(self) -> None:
        cookies = await self.login("admin@example.com")
        create = await request(
            "POST", "/api/v1/users", cookies=cookies, headers=MUTATION_HEADERS,
            body={"name": "Admin Lain", "email": "new@example.com", "role": "ADMIN", "password": NEW_PASSWORD},
        )
        self.assertEqual(create.status_code, 409)
        for target, email, status in (
            (3, "accountant@example.com", "ACTIVE"),
            (1, "changed@example.com", "ACTIVE"),
            (1, "admin@example.com", "INACTIVE"),
        ):
            with self.subTest(target=target, email=email, status=status):
                update = await request(
                    "PUT", f"/api/v1/users/{target}", cookies=cookies, headers=MUTATION_HEADERS,
                    body={"name": "Nama Baru", "email": email, "role": "ADMIN", "status": status},
                )
                self.assertEqual(update.status_code, 409)
        profile = await request(
            "PUT", "/api/v1/users/1", cookies=cookies, headers=MUTATION_HEADERS,
            body={"name": "Nama Admin Baru", "email": "admin@example.com", "role": "ADMIN", "status": "ACTIVE"},
        )
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(profile.json()["name"], "Nama Admin Baru")

    async def test_password_reset_revokes_only_target_sessions(self) -> None:
        old_sessions = [await self.login("accountant@example.com") for _ in range(2)]
        other_session = await self.login("other@example.com")
        admin_session = await self.login("admin@example.com")
        with self.assertLogs(user_service.logger, level="INFO") as audit:
            response = await request(
                "POST", "/api/v1/users/3/reset-password", cookies=admin_session, headers=MUTATION_HEADERS,
                body={"adminPassword": PASSWORD, "newPassword": NEW_PASSWORD, "confirmPassword": NEW_PASSWORD},
            )
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.body, b"")
        self.assertEqual(response.cookies(), {})
        self.assertIn("actor_id=1 target_id=3", audit.output[0])
        self.assertIn("outcome=success", audit.output[0])
        self.assertNotIn(PASSWORD, audit.output[0])
        self.assertNotIn(NEW_PASSWORD, audit.output[0])
        with Session(self.engine) as db:
            user = db.get(User, 3)
            self.assertTrue(verify_password(NEW_PASSWORD, user.password_hash))
            self.assertEqual(user.email, "accountant@example.com")
            self.assertNotEqual(user.password_hash, self.password_hash)
        for cookies in old_sessions:
            access = await request("GET", "/api/v1/auth/session", cookies=cookies)
            refresh = await request("POST", "/api/v1/auth/refresh", cookies=cookies, headers=MUTATION_HEADERS)
            self.assertEqual((access.status_code, refresh.status_code), (401, 401))
        for cookies in [admin_session, other_session]:
            response = await request("GET", "/api/v1/auth/session", cookies=cookies)
            self.assertEqual(response.status_code, 200)
        old_login = await request(
            "POST", "/api/v1/auth/login", headers=MUTATION_HEADERS,
            body={"email": "accountant@example.com", "password": PASSWORD},
        )
        self.assertEqual(old_login.status_code, 401)
        await self.login("accountant@example.com", NEW_PASSWORD)

    async def test_reset_authorization_target_and_browser_guard(self) -> None:
        admin_session = await self.login("admin@example.com")
        accountant_session = await self.login("accountant@example.com")
        payload = {"adminPassword": PASSWORD, "newPassword": NEW_PASSWORD, "confirmPassword": NEW_PASSWORD}
        for user_id, cookies, headers, body, code in (
            (3, None, MUTATION_HEADERS, payload, 401),
            (3, accountant_session, MUTATION_HEADERS, payload, 403),
            (3, admin_session, {**MUTATION_HEADERS, "origin": "http://invalid.test"}, payload, 403),
            (3, admin_session, {**MUTATION_HEADERS, "x-requested-with": "invalid"}, payload, 403),
            (3, admin_session, MUTATION_HEADERS, {**payload, "actor_id": 1}, 422),
            (999, admin_session, MUTATION_HEADERS, {**payload, "adminPassword": "wrong"}, 403),
            (999, admin_session, MUTATION_HEADERS, payload, 404),
            (1, admin_session, MUTATION_HEADERS, payload, 409),
        ):
            with self.subTest(user_id=user_id, expected=code):
                response = await request(
                    "POST", f"/api/v1/users/{user_id}/reset-password",
                    cookies=cookies, headers=headers, body=body,
                )
                self.assertEqual(response.status_code, code)
        with Session(self.engine) as db:
            self.assertEqual(db.get(User, 3).password_hash, self.password_hash)

    async def test_reauthentication_limit_is_shared_across_targets_ips_and_sessions(self) -> None:
        first = await self.login("admin@example.com")
        second = await self.login("admin@example.com")
        path = "/api/v1/users/{}/reset-password"
        payload = {"adminPassword": "incorrect-secret", "newPassword": NEW_PASSWORD, "confirmPassword": NEW_PASSWORD}
        with self.assertLogs(user_service.logger, level="WARNING") as audit:
            for index in range(5):
                response = await request(
                    "POST", path.format(index + 2), cookies=first, headers=MUTATION_HEADERS,
                    body=payload, client_ip=f"198.51.100.{index + 1}",
                )
                self.assertEqual(response.status_code, 403)
            blocked = await request(
                "POST", path.format(3), cookies=second, headers=MUTATION_HEADERS,
                body={**payload, "adminPassword": PASSWORD},
            )
        self.assertEqual(blocked.status_code, 429)
        self.assertGreater(int(dict(blocked.headers)["retry-after"]), 0)
        self.assertIn("Retry-After", dict(blocked.headers)["access-control-expose-headers"])
        self.assertIn("outcome=rate_limited", audit.output[-1])
        self.assertNotIn(payload["adminPassword"], "\n".join(audit.output))
        with Session(self.engine) as db:
            self.assertEqual(db.get(User, 3).password_hash, self.password_hash)

    async def test_credential_validation_does_not_echo_inputs(self) -> None:
        cookies = await self.login("admin@example.com")
        path = "/api/v1/users/3/reset-password"
        payload = {"adminPassword": PASSWORD, "newPassword": NEW_PASSWORD, "confirmPassword": NEW_PASSWORD}
        for invalid in (
            {**payload, "confirmPassword": "private-incorrect-passphrase"},
            {**payload, "newPassword": "passwordpassword", "confirmPassword": "passwordpassword"},
            {**payload, "newPassword": " " * 20, "confirmPassword": " " * 20},
            {**payload, "newPassword": "short!", "confirmPassword": "short!"},
            {**payload, "newPassword": "x" * 129, "confirmPassword": "x" * 129},
            {**payload, "newPassword": PASSWORD, "confirmPassword": PASSWORD},
            {**payload, PASSWORD: NEW_PASSWORD},
            [payload],
            b'{"adminPassword": "Correct-password-1", invalid',
        ):
            response = await request("POST", path, cookies=cookies, headers=MUTATION_HEADERS, body=invalid)
            self.assertEqual(response.status_code, 422, response.body)
            for secret in (PASSWORD, "private-incorrect-passphrase", "Bunga tumbuh", "passwordpassword"):
                self.assertNotIn(secret, response.body.decode())

        for endpoint in ("/api/v1/users", "/api/v1/auth/login"):
            for invalid in ([{"password": PASSWORD}], b'{"password": "Correct-password-1", invalid'):
                response = await request(
                    "POST", endpoint, body=invalid, cookies=cookies, headers=MUTATION_HEADERS,
                )
                self.assertEqual(response.status_code, 422)
                self.assertNotIn(PASSWORD, response.body.decode())

    async def test_reset_inactive_user_with_legacy_admin_password(self) -> None:
        legacy = "Legacy1!"
        with Session(self.engine) as db:
            db.get(User, 1).password_hash = hash_password(legacy)
            db.commit()
        cookies = await self.login("admin@example.com", legacy)
        response = await request(
            "POST", "/api/v1/users/4/reset-password", cookies=cookies, headers=MUTATION_HEADERS,
            body={"adminPassword": legacy, "newPassword": NEW_PASSWORD, "confirmPassword": NEW_PASSWORD},
        )
        self.assertEqual(response.status_code, 204)
        with Session(self.engine) as db:
            user = db.get(User, 4)
            self.assertFalse(user.status)
            self.assertTrue(verify_password(NEW_PASSWORD, user.password_hash))
        login = await request(
            "POST", "/api/v1/auth/login", headers=MUTATION_HEADERS,
            body={"email": "inactive@example.com", "password": NEW_PASSWORD},
        )
        self.assertEqual(login.status_code, 401)

    async def test_maximum_length_password_round_trips_through_login(self) -> None:
        cookies = await self.login("admin@example.com")
        password = "aあ" * 64
        response = await request(
            "POST", "/api/v1/users", cookies=cookies, headers=MUTATION_HEADERS,
            body={"name": "Akun Panjang", "email": "long@example.com", "role": "ACCOUNTANT", "branchId": 1, "password": password},
        )
        self.assertEqual(response.status_code, 201)
        await self.login("long@example.com", password)

    async def test_reset_rolls_back_if_revocation_or_commit_fails(self) -> None:
        cookies = await self.login("admin@example.com")
        await self.login("accountant@example.com")
        for failure in ("revocation", "commit"):
            with self.subTest(failure=failure), self.assertLogs(user_service.logger, level="WARNING") as audit:
                if failure == "revocation":
                    def fail_after_revoking(db, user_id):
                        revoke_sessions(db, user_id)
                        raise RuntimeError(NEW_PASSWORD)

                    revoke_sessions = user_service._revoke_active_sessions
                    fault = patch.object(user_service, "_revoke_active_sessions", side_effect=fail_after_revoking)
                else:
                    fault = patch.object(Session, "commit", side_effect=RuntimeError(NEW_PASSWORD))
                with fault:
                    response = await request(
                        "POST", "/api/v1/users/3/reset-password", cookies=cookies, headers=MUTATION_HEADERS,
                        body={"adminPassword": PASSWORD, "newPassword": NEW_PASSWORD, "confirmPassword": NEW_PASSWORD},
                    )
                self.assertEqual(response.status_code, 500)
                self.assertNotIn(NEW_PASSWORD, response.body.decode())
                self.assertIn("outcome=storage_failed", audit.output[-1])
                self.assertNotIn(NEW_PASSWORD, "\n".join(audit.output))
            with Session(self.engine) as db:
                self.assertEqual(db.get(User, 3).password_hash, self.password_hash)
                session = db.scalar(select(AuthSession).where(AuthSession.user_id == 3))
                self.assertIsNone(session.revoked_at)


if __name__ == "__main__":
    unittest.main()
