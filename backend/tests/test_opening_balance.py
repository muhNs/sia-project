import asyncio
from dataclasses import dataclass
import json
import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.database.models.enums import UserRole
from app.database.models.user import User
from app.database.session import get_db
from app.main import app
from app.services.auth import service as auth_service


ORIGIN = "http://localhost:5173"
HEADERS = {
    "content-type": "application/json",
    "origin": ORIGIN,
    "x-requested-with": "XMLHttpRequest",
}


@dataclass
class Response:
    status_code: int
    headers: list[tuple[str, str]]
    body: bytes

    def json(self):
        return json.loads(self.body) if self.body else None

    def cookies(self) -> dict[str, str]:
        from http.cookies import SimpleCookie

        result: dict[str, str] = {}
        for name, value in self.headers:
            if name == "set-cookie":
                parsed = SimpleCookie()
                parsed.load(value)
                result.update({key: morsel.value for key, morsel in parsed.items()})
        return result


async def request(method, path, *, body=None, cookies=None, headers=None) -> Response:
    raw_body = b"" if body is None else json.dumps(body).encode()
    raw_headers = [
        (key.lower().encode(), value.encode()) for key, value in (headers or {}).items()
    ]
    if cookies:
        raw_headers.append(
            (b"cookie", "; ".join(f"{key}={value}" for key, value in cookies.items()).encode())
        )
    messages = []
    sent = False

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": raw_body, "more_body": False}
        await asyncio.sleep(0)
        return {"type": "http.disconnect"}

    async def send(message):
        messages.append(message)

    query = b""
    request_path = path
    if "?" in path:
        request_path, raw_query = path.split("?", 1)
        query = raw_query.encode()
    await app(
        {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.3"},
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": request_path,
            "raw_path": request_path.encode(),
            "query_string": query,
            "root_path": "",
            "headers": raw_headers,
            "client": ("198.51.100.30", 12345),
            "server": ("testserver", 80),
            "state": {},
        },
        receive,
        send,
    )
    start = next(message for message in messages if message["type"] == "http.response.start")
    response_body = b"".join(
        message.get("body", b"")
        for message in messages
        if message["type"] == "http.response.body"
    )
    return Response(
        int(start["status"]),
        [(key.decode(), value.decode()) for key, value in start.get("headers", [])],
        response_body,
    )


class OpeningBalanceApiTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        schema = [
            "CREATE TABLE users (id INTEGER PRIMARY KEY, nama VARCHAR(100) NOT NULL, email VARCHAR(150) UNIQUE NOT NULL, password_hash VARCHAR(255) NOT NULL, role VARCHAR(20) NOT NULL, status BOOLEAN NOT NULL, created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL)",
            "CREATE TABLE accounts (kode_akun VARCHAR(20) PRIMARY KEY, nama_akun VARCHAR(100) NOT NULL, kategori_akun VARCHAR(20) NOT NULL, subkategori_akun VARCHAR(100), saldo_normal VARCHAR(10) NOT NULL, status VARCHAR(10) NOT NULL, created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL)",
            "CREATE TABLE auth_sessions (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, session_id VARCHAR(64) UNIQUE NOT NULL, refresh_token_hash VARCHAR(255) NOT NULL, expires_at DATETIME NOT NULL, revoked_at DATETIME, created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL)",
            "CREATE TABLE journals (id INTEGER PRIMARY KEY AUTOINCREMENT, nomor_jurnal VARCHAR(30) UNIQUE NOT NULL, tanggal DATE NOT NULL, deskripsi TEXT NOT NULL, jenis_jurnal VARCHAR(20) DEFAULT 'GENERAL' NOT NULL, status VARCHAR(20) DEFAULT 'DRAFT' NOT NULL, sumber VARCHAR(20) DEFAULT 'MANUAL' NOT NULL, numbering_mode VARCHAR(20) DEFAULT 'MANUAL' NOT NULL, opening_marker INTEGER GENERATED ALWAYS AS (CASE WHEN jenis_jurnal = 'OPENING' THEN 1 ELSE NULL END) STORED, created_by INTEGER NOT NULL, created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL)",
            "CREATE UNIQUE INDEX uq_journals_single_opening ON journals(opening_marker)",
            "CREATE TABLE journal_details (id INTEGER PRIMARY KEY AUTOINCREMENT, journal_id INTEGER NOT NULL, line_no INTEGER NOT NULL, kode_akun VARCHAR(20) NOT NULL, debit DECIMAL(19,2) NOT NULL, kredit DECIMAL(19,2) NOT NULL, UNIQUE(journal_id,line_no))",
            "CREATE TABLE journal_code_sequences (id INTEGER PRIMARY KEY AUTOINCREMENT, tanggal_pembuatan DATE NOT NULL, tipe_kode VARCHAR(3) NOT NULL, last_value INTEGER NOT NULL, UNIQUE(tanggal_pembuatan,tipe_kode))",
            "CREATE TABLE journal_idempotencies (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, operation VARCHAR(30) NOT NULL, idempotency_key VARCHAR(128) NOT NULL, payload_hash VARCHAR(64) NOT NULL, response_json TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL, UNIQUE(user_id,operation,idempotency_key))",
        ]
        with cls.engine.begin() as connection:
            for statement in schema:
                connection.exec_driver_sql(statement)

        def isolated_db():
            with Session(cls.engine, autoflush=False, expire_on_commit=False) as db:
                yield db

        app.dependency_overrides[get_db] = isolated_db

    @classmethod
    def tearDownClass(cls):
        app.dependency_overrides.pop(get_db, None)
        cls.engine.dispose()

    def setUp(self):
        with auth_service._attempts_lock:
            auth_service._attempts.clear()
        with self.engine.begin() as connection:
            for table in (
                "journal_idempotencies",
                "journal_details",
                "journals",
                "journal_code_sequences",
                "auth_sessions",
                "accounts",
                "users",
            ):
                connection.exec_driver_sql(f"DELETE FROM {table}")
        with Session(self.engine) as db:
            db.add_all(
                [
                    User(id=1, nama="Admin", email="admin@example.com", password_hash=hash_password("Password-1"), role=UserRole.ADMIN, status=True),
                    User(id=2, nama="Accountant", email="accountant@example.com", password_hash=hash_password("Password-1"), role=UserRole.ACCOUNTANT, status=True),
                ]
            )
            db.commit()
        with self.engine.begin() as connection:
            for values in (
                ("1001", "Kas", "ASSET", "DEBIT", "ACTIVE"),
                ("1002", "Bank", "ASSET", "DEBIT", "ACTIVE"),
                ("2001", "Utang", "LIABILITY", "CREDIT", "ACTIVE"),
                ("3001", "Modal", "EQUITY", "CREDIT", "ACTIVE"),
                ("4001", "Pendapatan", "REVENUE", "CREDIT", "ACTIVE"),
                ("1200", "Aset Nonaktif", "ASSET", "DEBIT", "INACTIVE"),
            ):
                connection.exec_driver_sql(
                    "INSERT INTO accounts (kode_akun,nama_akun,kategori_akun,saldo_normal,status) VALUES (?,?,?,?,?)",
                    values,
                )

    async def login(self, email):
        response = await request(
            "POST",
            "/api/v1/auth/login",
            body={"email": email, "password": "Password-1"},
            headers=HEADERS,
        )
        self.assertEqual(response.status_code, 200, response.body)
        return response.cookies()

    @staticmethod
    def payload(debit_code="1001", credit_code="3001", amount="1000000.00"):
        return {
            "openingDate": "2026-11-01",
            "description": "Saldo awal penggunaan sistem",
            "lines": [
                {"accountCode": debit_code, "debit": amount, "credit": "0.00"},
                {"accountCode": credit_code, "debit": "0.00", "credit": amount},
            ],
        }

    async def test_access_empty_create_get_duplicate_and_general_id(self):
        unauthorized = await request("GET", "/api/v1/opening-balance")
        self.assertEqual(unauthorized.status_code, 401, unauthorized.body)

        admin = await self.login("admin@example.com")
        forbidden = await request("GET", "/api/v1/opening-balance", cookies=admin)
        self.assertEqual(forbidden.status_code, 403, forbidden.body)

        accountant = await self.login("accountant@example.com")
        empty = await request("GET", "/api/v1/opening-balance", cookies=accountant)
        self.assertEqual(empty.status_code, 200, empty.body)
        self.assertIsNone(empty.json())

        created = await request(
            "POST",
            "/api/v1/opening-balance",
            body=self.payload(),
            cookies=accountant,
            headers=HEADERS,
        )
        self.assertEqual(created.status_code, 201, created.body)
        result = created.json()
        self.assertEqual(result["type"], "OPENING")
        self.assertEqual(result["status"], "DRAFT")
        self.assertRegex(result["transactionCode"], r"^OPEN-\d{8}-00001$")
        self.assertEqual(result["totalDebit"], "1000000.00")
        self.assertEqual(result["totalCredit"], "1000000.00")

        loaded = await request("GET", "/api/v1/opening-balance", cookies=accountant)
        self.assertEqual(loaded.status_code, 200, loaded.body)
        self.assertEqual(loaded.json(), result)

        duplicate = await request(
            "POST",
            "/api/v1/opening-balance",
            body=self.payload("1002", "2001"),
            cookies=accountant,
            headers=HEADERS,
        )
        self.assertEqual(duplicate.status_code, 409, duplicate.body)

        with self.engine.begin() as connection:
            general_id = connection.exec_driver_sql(
                "INSERT INTO journals (nomor_jurnal,tanggal,deskripsi,jenis_jurnal,status,sumber,numbering_mode,created_by) VALUES (?,?,?,?,?,?,?,?)",
                ("GENERAL-1", "2026-11-01", "Umum", "GENERAL", "DRAFT", "MANUAL", "MANUAL", 2),
            ).lastrowid
        wrong_type = await request(
            "PUT",
            f"/api/v1/opening-balance/{general_id}",
            body=self.payload(),
            cookies=accountant,
            headers=HEADERS,
        )
        self.assertEqual(wrong_type.status_code, 404, wrong_type.body)

    async def test_rejects_invalid_opening_balance_payloads_atomically(self):
        accountant = await self.login("accountant@example.com")
        cases = []

        imbalance = self.payload()
        imbalance["lines"][1]["credit"] = "999999.99"
        cases.append(("imbalance", imbalance))

        duplicate_account = self.payload("1001", "1001")
        cases.append(("duplicate", duplicate_account))

        outside_category = self.payload("1001", "4001")
        cases.append(("outside-category", outside_category))

        inactive = self.payload("1200", "3001")
        cases.append(("inactive", inactive))

        missing = self.payload("9999", "3001")
        cases.append(("missing", missing))

        both_positive = self.payload()
        both_positive["lines"][0]["credit"] = "1.00"
        cases.append(("both-positive", both_positive))

        both_zero = self.payload()
        both_zero["lines"][0]["debit"] = "0.00"
        cases.append(("both-zero", both_zero))

        one_line = self.payload()
        one_line["lines"] = one_line["lines"][:1]
        cases.append(("one-line", one_line))

        overprecision = self.payload()
        overprecision["lines"][0]["debit"] = "1000000.001"
        cases.append(("overprecision", overprecision))

        for name, payload in cases:
            with self.subTest(name=name):
                response = await request(
                    "POST",
                    "/api/v1/opening-balance",
                    body=payload,
                    cookies=accountant,
                    headers=HEADERS,
                )
                self.assertEqual(response.status_code, 422, response.body)
                loaded = await request(
                    "GET", "/api/v1/opening-balance", cookies=accountant
                )
                self.assertIsNone(loaded.json())

    async def test_update_post_locking_and_journal_regression(self):
        accountant = await self.login("accountant@example.com")
        created = await request(
            "POST",
            "/api/v1/opening-balance",
            body=self.payload(),
            cookies=accountant,
            headers=HEADERS,
        )
        self.assertEqual(created.status_code, 201, created.body)
        journal_id = created.json()["journalId"]
        transaction_code = created.json()["transactionCode"]

        updated_payload = self.payload("1002", "2001", "2500000.00")
        updated_payload["description"] = "Saldo awal diperbarui"
        updated = await request(
            "PUT",
            f"/api/v1/opening-balance/{journal_id}",
            body=updated_payload,
            cookies=accountant,
            headers=HEADERS,
        )
        self.assertEqual(updated.status_code, 200, updated.body)
        self.assertEqual(updated.json()["transactionCode"], transaction_code)
        self.assertEqual(updated.json()["description"], "Saldo awal diperbarui")

        with self.engine.begin() as connection:
            connection.exec_driver_sql(
                "UPDATE accounts SET status = 'INACTIVE' WHERE kode_akun = '1002'"
            )
        invalid_post = await request(
            "POST",
            f"/api/v1/opening-balance/{journal_id}/post",
            cookies=accountant,
            headers=HEADERS,
        )
        self.assertEqual(invalid_post.status_code, 422, invalid_post.body)

        with self.engine.begin() as connection:
            connection.exec_driver_sql(
                "UPDATE accounts SET status = 'ACTIVE' WHERE kode_akun = '1002'"
            )
        posted = await request(
            "POST",
            f"/api/v1/opening-balance/{journal_id}/post",
            cookies=accountant,
            headers=HEADERS,
        )
        self.assertEqual(posted.status_code, 200, posted.body)
        self.assertEqual(posted.json()["status"], "POSTED")

        locked = await request(
            "PUT",
            f"/api/v1/opening-balance/{journal_id}",
            body=updated_payload,
            cookies=accountant,
            headers=HEADERS,
        )
        self.assertEqual(locked.status_code, 409, locked.body)

        repeated = await request(
            "POST",
            f"/api/v1/opening-balance/{journal_id}/post",
            cookies=accountant,
            headers=HEADERS,
        )
        self.assertEqual(repeated.status_code, 200, repeated.body)
        self.assertEqual(repeated.json(), posted.json())

        journal_list = await request("GET", "/api/v1/journals", cookies=accountant)
        self.assertEqual(journal_list.status_code, 200, journal_list.body)
        self.assertEqual(journal_list.json()["items"][0]["type"], "OPENING")

        general_post = await request(
            "POST",
            f"/api/v1/journals/{journal_id}/post",
            cookies=accountant,
            headers=HEADERS,
        )
        self.assertEqual(general_post.status_code, 409, general_post.body)


if __name__ == "__main__":
    unittest.main()
