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

from app.core.config import get_settings
from app.core.security import hash_password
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
    body: dict[str, object] | None = None,
    cookies: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
) -> AsgiResponse:
    parsed_url = urlsplit(url)
    raw_body = b"" if body is None else json.dumps(body).encode()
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
        "client": ("198.51.100.20", 43210),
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
        with cls.engine.begin() as connection:
            connection.exec_driver_sql(
                """
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    nama VARCHAR(100) NOT NULL,
                    email VARCHAR(150) NOT NULL UNIQUE,
                    password_hash VARCHAR(255) NOT NULL,
                    role VARCHAR(20) NOT NULL,
                    status BOOLEAN NOT NULL,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            connection.exec_driver_sql(
                """
                CREATE TABLE auth_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    session_id VARCHAR(64) NOT NULL UNIQUE,
                    refresh_token_hash VARCHAR(255) NOT NULL,
                    expires_at DATETIME NOT NULL,
                    revoked_at DATETIME,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(user_id) REFERENCES users(id)
                )
                """
            )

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
                    User(id=2, nama="Admin Cadangan", email="backup@example.com", password_hash=self.password_hash, role=UserRole.ADMIN, status=True),
                    User(id=3, nama="Accountant Aktif", email="accountant@example.com", password_hash=self.password_hash, role=UserRole.ACCOUNTANT, status=True),
                    User(id=4, nama="Accountant Nonaktif", email="inactive@example.com", password_hash=self.password_hash, role=UserRole.ACCOUNTANT, status=False),
                    User(id=5, nama="Alpha User", email="alpha@example.com", password_hash=self.password_hash, role=UserRole.ACCOUNTANT, status=True),
                    User(id=6, nama="Beta User", email="beta@example.com", password_hash=self.password_hash, role=UserRole.ACCOUNTANT, status=True),
                ]
            )
            db.commit()
        with auth_service._attempts_lock:
            auth_service._attempts.clear()

    async def login(self, email: str) -> dict[str, str]:
        response = await request(
            "POST",
            "/api/v1/auth/login",
            body={"email": email, "password": PASSWORD},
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
            {"id", "name", "email", "role", "status", "createdAt", "updatedAt"},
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
                "role": "ACCOUNTANT",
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
                "role": "ACCOUNTANT",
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
                "role": "ACCOUNTANT",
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
                "role": "ACCOUNTANT",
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
                    "role": "ACCOUNTANT",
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
                "role": "ACCOUNTANT",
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
                "role": "ACCOUNTANT",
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

    def test_last_active_admin_is_preserved(self) -> None:
        with Session(self.engine, expire_on_commit=False) as db:
            user_service.update_user_status(
                db,
                2,
                UserStatusUpdate(status=UserStatus.INACTIVE),
                actor_id=1,
            )
            with self.assertRaises(user_service.UserConflictError):
                user_service.update_user_status(
                    db,
                    1,
                    UserStatusUpdate(status=UserStatus.INACTIVE),
                    actor_id=999,
                )


if __name__ == "__main__":
    unittest.main()
