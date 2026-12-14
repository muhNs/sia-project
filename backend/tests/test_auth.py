import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http.cookies import SimpleCookie
import json
import unittest

from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.security import encode_token, hash_password, hash_refresh_token, utc_timestamp
from app.database.models.auth_session import AuthSession
from app.database.models.enums import UserRole
from app.database.models.user import User
from app.database.session import get_db
from app.main import app
from app.middleware.authorization import require_roles
from app.services.auth import service

ORIGIN = get_settings().cors_origins[0]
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

    def set_cookie_headers(self) -> list[str]:
        return [value for name, value in self.headers if name == "set-cookie"]


async def request(
    method: str,
    path: str,
    *,
    body: dict[str, object] | None = None,
    cookies: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
) -> AsgiResponse:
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
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": raw_headers,
        "client": ("198.51.100.10", 43210),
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


class AuthApiTests(unittest.IsolatedAsyncioTestCase):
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
                    id INTEGER PRIMARY KEY,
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
            with Session(
                cls.engine,
                autoflush=False,
                expire_on_commit=False,
            ) as db:
                yield db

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
            self.admin = User(
                id=1,
                nama="Admin SIA",
                email="admin@example.com",
                password_hash=hash_password("Correct-password-1"),
                role=UserRole.ADMIN,
                status=True,
            )
            self.inactive = User(
                id=2,
                nama="Inactive User",
                email="inactive@example.com",
                password_hash=hash_password("Correct-password-1"),
                role=UserRole.ACCOUNTANT,
                status=False,
            )
            db.add_all([self.admin, self.inactive])
            db.commit()
        with service._attempts_lock:
            service._attempts.clear()

    async def test_authentication_authorization_rotation_and_logout(self) -> None:
        missing_origin = await request(
            "POST",
            "/api/v1/auth/login",
            body={"email": "admin@example.com", "password": "Correct-password-1"},
            headers={"content-type": "application/json"},
        )
        self.assertEqual(missing_origin.status_code, 403)

        invalid_details = []
        for email, password in (
            ("unknown@example.com", "Correct-password-1"),
            ("admin@example.com", "wrong-password"),
            ("inactive@example.com", "Correct-password-1"),
        ):
            response = await request(
                "POST",
                "/api/v1/auth/login",
                body={"email": email, "password": password},
                headers=MUTATION_HEADERS,
            )
            self.assertEqual(response.status_code, 401)
            invalid_details.append(response.json())
        self.assertEqual(invalid_details[0], invalid_details[1])
        self.assertEqual(invalid_details[1], invalid_details[2])

        visible_password = "x" * 129
        invalid_payload = await request(
            "POST",
            "/api/v1/auth/login",
            body={"email": "admin@example.com", "password": visible_password},
            headers=MUTATION_HEADERS,
        )
        self.assertEqual(invalid_payload.status_code, 422)
        self.assertNotIn(visible_password, invalid_payload.body.decode())

        no_cookie = await request("GET", "/api/v1/coa")
        self.assertEqual(no_cookie.status_code, 401)

        login_response = await request(
            "POST",
            "/api/v1/auth/login",
            body={"email": "ADMIN@EXAMPLE.COM", "password": "Correct-password-1"},
            headers=MUTATION_HEADERS,
        )
        self.assertEqual(login_response.status_code, 200)
        self.assertEqual(login_response.json()["email"], "admin@example.com")
        self.assertIn(
            ("access-control-allow-credentials", "true"),
            login_response.headers,
        )
        login_cookies = login_response.cookies()
        self.assertEqual(set(login_cookies), {"access_token", "refresh_token"})
        cookie_headers = login_response.set_cookie_headers()
        self.assertTrue(any("Path=/api/v1;" in value and "HttpOnly" in value for value in cookie_headers))
        self.assertTrue(any("Path=/api/v1/auth;" in value and "HttpOnly" in value for value in cookie_headers))

        active_session = await request(
            "GET",
            "/api/v1/auth/session",
            cookies={"access_token": login_cookies["access_token"]},
        )
        self.assertEqual(active_session.status_code, 200)
        self.assertEqual(active_session.json()["role"], "ADMIN")

        denied_dependency = require_roles("AUDITOR")
        with self.assertRaises(HTTPException) as denied:
            denied_dependency(self.admin)
        self.assertEqual(denied.exception.status_code, 403)

        old_refresh = login_cookies["refresh_token"]
        refresh_response = await request(
            "POST",
            "/api/v1/auth/refresh",
            cookies={"refresh_token": old_refresh},
            headers=MUTATION_HEADERS,
        )
        self.assertEqual(refresh_response.status_code, 204)
        rotated_cookies = refresh_response.cookies()
        self.assertNotEqual(rotated_cookies["refresh_token"], old_refresh)
        with Session(self.engine) as db:
            auth_session = db.scalar(select(AuthSession))
            self.assertEqual(
                auth_session.refresh_token_hash,
                hash_refresh_token(rotated_cookies["refresh_token"]),
            )

        replay_response = await request(
            "POST",
            "/api/v1/auth/refresh",
            cookies={"refresh_token": old_refresh},
            headers=MUTATION_HEADERS,
        )
        self.assertEqual(replay_response.status_code, 401)
        with Session(self.engine) as db:
            replayed_session = db.scalar(select(AuthSession))
            self.assertIsNotNone(replayed_session.revoked_at)

        second_login = await request(
            "POST",
            "/api/v1/auth/login",
            body={"email": "admin@example.com", "password": "Correct-password-1"},
            headers=MUTATION_HEADERS,
        )
        second_cookies = second_login.cookies()
        logout_response = await request(
            "POST",
            "/api/v1/auth/logout",
            cookies=second_cookies,
            headers=MUTATION_HEADERS,
        )
        self.assertEqual(logout_response.status_code, 204)
        self.assertTrue(all("Max-Age=0" in value for value in logout_response.set_cookie_headers()))

        repeated_logout = await request(
            "POST",
            "/api/v1/auth/logout",
            cookies=second_cookies,
            headers=MUTATION_HEADERS,
        )
        self.assertEqual(repeated_logout.status_code, 204)

        fallback_login = await request(
            "POST",
            "/api/v1/auth/login",
            body={"email": "admin@example.com", "password": "Correct-password-1"},
            headers=MUTATION_HEADERS,
        )
        fallback_cookies = fallback_login.cookies()
        with Session(self.engine) as db:
            fallback_session = db.scalars(
                select(AuthSession).order_by(AuthSession.id.desc())
            ).first()
            fallback_session_id = fallback_session.id
        now = datetime.now(UTC)
        settings = get_settings()
        expired_access = encode_token(
            {
                "sub": str(fallback_session.user_id),
                "sid": fallback_session.session_id,
                "jti": "expired-access-for-logout",
                "token_type": "access",
                "iat": utc_timestamp(now - timedelta(minutes=2)),
                "exp": utc_timestamp(now - timedelta(minutes=1)),
                "iss": settings.jwt_issuer,
                "aud": settings.jwt_audience,
            },
            "access",
        )
        fallback_logout = await request(
            "POST",
            "/api/v1/auth/logout",
            cookies={
                "access_token": expired_access,
                "refresh_token": fallback_cookies["refresh_token"],
            },
            headers=MUTATION_HEADERS,
        )
        self.assertEqual(fallback_logout.status_code, 204)
        with Session(self.engine) as db:
            revoked_session = db.get(AuthSession, fallback_session_id)
            self.assertIsNotNone(revoked_session.revoked_at)

    async def test_login_rate_limit_by_email_and_ip(self) -> None:
        for _ in range(get_settings().login_max_attempts):
            response = await request(
                "POST",
                "/api/v1/auth/login",
                body={"email": "admin@example.com", "password": "wrong-password"},
                headers=MUTATION_HEADERS,
            )
            self.assertEqual(response.status_code, 401)

        limited = await request(
            "POST",
            "/api/v1/auth/login",
            body={"email": "admin@example.com", "password": "wrong-password"},
            headers=MUTATION_HEADERS,
        )
        self.assertEqual(limited.status_code, 429)
        self.assertTrue(any(name == "retry-after" for name, _ in limited.headers))


if __name__ == "__main__":
    unittest.main()
