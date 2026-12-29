import asyncio
from dataclasses import dataclass
import json
import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from tests.branch_fixtures import create_sqlite_schema

from app.core.config import get_settings
from app.core.security import hash_password
from app.database.models.ai_agent_thread import AIAgentThread
from app.database.models.enums import UserRole
from app.database.models.user import User
from app.database.session import get_db
from app.main import app
from app.services.ai_agent.tools import DatabaseThreadStore
from app.services.auth import service as auth_service
from app.services.journals.schemas import JournalDraftPayload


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


async def request(method, path, *, body=None, cookies=None, headers=None, on_response_chunk=None) -> Response:
    raw_body = b"" if body is None else body if isinstance(body, bytes) else json.dumps(body).encode()
    raw_headers = [(key.lower().encode(), value.encode()) for key, value in (headers or {}).items()]
    if cookies:
        raw_headers.append(
            (b"cookie", "; ".join(f"{key}={value}" for key, value in cookies.items()).encode())
        )
    messages = []
    sent = False
    response_done = asyncio.Event()

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": raw_body, "more_body": False}
        await response_done.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        messages.append(message)
        if message["type"] == "http.response.body":
            if on_response_chunk is not None and message.get("body"):
                on_response_chunk(message["body"])
            if not message.get("more_body", False):
                response_done.set()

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
            "client": ("198.51.100.20", 12345),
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


class JournalApiTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        create_sqlite_schema(cls.engine, accounting_config={"journal_cash_bank_account_codes": ["1001", "1002"]})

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
                "ai_agent_threads",
                "accounts",
                "users",
            ):
                connection.exec_driver_sql(f"DELETE FROM {table}")
        with Session(self.engine) as db:
            db.add_all(
                [
                    User(id=1, nama="Admin", email="admin@example.com", password_hash=hash_password("Password-1"), role=UserRole.ADMIN, status=True),
                    User(id=2, nama="Accountant", email="accountant@example.com", password_hash=hash_password("Password-1"), role=UserRole.ACCOUNTANT, branch_id=1, status=True),
                    User(id=3, nama="Other", email="other@example.com", password_hash=hash_password("Password-1"), role=UserRole.ACCOUNTANT, branch_id=1, status=True),
                ]
            )
            db.commit()
        with self.engine.begin() as connection:
            for values in (
                ("1001", "Kas", "ASSET", "DEBIT", "ACTIVE"),
                ("1002", "Bank", "ASSET", "DEBIT", "ACTIVE"),
                ("4001", "Pendapatan", "REVENUE", "CREDIT", "ACTIVE"),
                ("5001", "Beban", "EXPENSE", "DEBIT", "ACTIVE"),
                ("9999", "Nonaktif", "EXPENSE", "DEBIT", "INACTIVE"),
            ):
                connection.exec_driver_sql(
                    "INSERT INTO accounts (branch_id,kode_akun,nama_akun,kategori_akun,saldo_normal,status) VALUES (1,?,?,?,?,?)",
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
    def journal(code, debit_code, credit_code, description="Transaksi"):
        return {
            "transactionCode": code,
            "transactionDate": "2026-11-19",
            "description": description,
            "lines": [
                {"accountCode": debit_code, "debit": "100.00", "credit": "0.00"},
                {"accountCode": credit_code, "debit": "0.00", "credit": "100.00"},
            ],
        }

    async def test_coa_import_and_ledger_export_http_contract(self):
        csv_file = b"TYPE,KODE,AKUN,REPORT_GROUP\nEkuitas,3102,Prive,EKUITAS_LAIN\nAset,0011,Kas Baru,ASET_LANCAR\n"
        boundary = "coa-test-boundary"
        multipart = (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"coa.csv\"\r\n"
            "Content-Type: text/csv\r\n\r\n"
        ).encode() + csv_file + f"\r\n--{boundary}--\r\n".encode()
        upload_headers = {**HEADERS, "content-type": f"multipart/form-data; boundary={boundary}"}

        unauthorized = await request("POST", "/api/v1/coa/import", body=multipart, headers=upload_headers)
        self.assertEqual(unauthorized.status_code, 401)
        owner = await self.login("accountant@example.com")
        no_file = await request("POST", "/api/v1/coa/import", cookies=owner, headers=HEADERS)
        self.assertEqual(no_file.status_code, 422, no_file.body)
        self.assertEqual(no_file.json()["detail"], [{"row": None, "field": "file", "message": "File wajib diunggah."}])
        browser_denied = await request("POST", "/api/v1/coa/import", body=multipart, cookies=owner, headers={"content-type": upload_headers["content-type"]})
        self.assertEqual(browser_denied.status_code, 403)

        created = await request("POST", "/api/v1/coa/import", body=multipart, cookies=owner, headers=upload_headers)
        self.assertEqual(created.status_code, 201, created.body)
        self.assertEqual(created.json(), {"created": 2, "skipped": 0})
        invalid_csv = b"TYPE,KODE,AKUN,REPORT_GROUP\nUnknown,0001,Salah,ASET_LANCAR\n"
        invalid_body = (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"bad.csv\"\r\n"
            "Content-Type: text/csv\r\n\r\n"
        ).encode() + invalid_csv + f"\r\n--{boundary}--\r\n".encode()
        invalid = await request("POST", "/api/v1/coa/import", body=invalid_body, cookies=owner, headers=upload_headers)
        self.assertEqual(invalid.status_code, 422, invalid.body)
        self.assertEqual(invalid.json()["detail"][0]["row"], 2)
        repeated = await request("POST", "/api/v1/coa/import", body=multipart, cookies=owner, headers=upload_headers)
        self.assertEqual(repeated.status_code, 200, repeated.body)
        self.assertEqual(repeated.json(), {"created": 0, "skipped": 2})
        admin = await self.login("admin@example.com")
        admin_import = await request("POST", "/api/v1/coa/import", body=multipart, cookies=admin, headers=upload_headers)
        self.assertEqual(admin_import.status_code, 403, admin_import.body)
        detail = await request("GET", "/api/v1/coa/3102", cookies=owner)
        self.assertEqual(detail.json()["saldo_normal"], "DEBIT")

        path = "/api/v1/ledger/export?account_code=0011&date_from=2026-11-19&date_to=2026-11-19&page=99&page_size=1"
        self.assertEqual((await request("GET", path)).status_code, 401)
        empty = await request("GET", path, cookies=owner)
        self.assertEqual(empty.status_code, 200, empty.body)
        self.assertEqual(empty.json()["entries"], [])
        self.assertNotIn("pagination", empty.json())
        self.assertEqual((await request("GET", "/api/v1/ledger/export?account_code=missing&date_from=2026-11-19&date_to=2026-11-19", cookies=owner)).status_code, 404)
        self.assertEqual((await request("GET", "/api/v1/ledger/export?account_code=0011&date_from=2026-11-20&date_to=2026-11-19", cookies=owner)).status_code, 422)

        draft = await request("POST", "/api/v1/journals/batch", body={"journals": [self.journal("LEDGER-TEST", "0011", "4001")]}, cookies=owner, headers={**HEADERS, "idempotency-key": "ledger-export"})
        self.assertEqual(draft.status_code, 201, draft.body)
        still_empty = await request("GET", path, cookies=owner)
        self.assertEqual(still_empty.json()["entries"], [])
        posted = await request("POST", f"/api/v1/journals/{draft.json()['journalIds'][0]}/post", cookies=owner, headers=HEADERS)
        self.assertEqual(posted.status_code, 200, posted.body)
        exported = await request("GET", path, cookies=owner)
        self.assertEqual(exported.status_code, 200, exported.body)
        self.assertEqual((await request("GET", path + "&branchId=1", cookies=admin)).status_code, 200)
        self.assertEqual(len(exported.json()["entries"]), 1)
        self.assertEqual(exported.json()["entries"][0]["runningBalance"], "100.00")
        self.assertEqual(exported.json()["summary"]["closingBalance"], "100.00")

    async def test_batch_numbering_idempotency_filter_and_export(self):
        cookies = await self.login("accountant@example.com")
        payload = {
            "journals": [
                self.journal("", "1001", "4001", "Kas masuk"),
                self.journal("", "5001", "1001", "Kas keluar"),
                self.journal("", "1001", "1002", "Transfer"),
                self.journal("", "5001", "4001", "Umum"),
            ]
        }
        headers = {**HEADERS, "idempotency-key": "batch-one"}
        created = await request("POST", "/api/v1/journals/batch", body=payload, cookies=cookies, headers=headers)
        self.assertEqual(created.status_code, 201, created.body)
        result = created.json()
        self.assertEqual(result["created"], 4)
        self.assertEqual(len(result["transactionCodes"]), 4)
        self.assertIn("-IN-", result["transactionCodes"][0])
        self.assertIn("-OUT-", result["transactionCodes"][1])
        self.assertIn("-TRF-", result["transactionCodes"][2])
        self.assertIn("-GEN-", result["transactionCodes"][3])

        replay = await request("POST", "/api/v1/journals/batch", body=payload, cookies=cookies, headers=headers)
        self.assertEqual(replay.status_code, 201)
        self.assertEqual(replay.json(), result)
        payload["journals"][0]["description"] = "Berubah"
        conflict = await request("POST", "/api/v1/journals/batch", body=payload, cookies=cookies, headers=headers)
        self.assertEqual(conflict.status_code, 409)

        listing = await request("GET", "/api/v1/journals?account_code=1001&page=1&page_size=2", cookies=cookies)
        self.assertEqual(listing.status_code, 200, listing.body)
        self.assertEqual(listing.json()["total"], 3)
        self.assertEqual(listing.json()["draftCount"], 3)
        exported = await request("GET", "/api/v1/journals/export?account_code=1001", cookies=cookies)
        self.assertEqual(exported.status_code, 200, exported.body)
        self.assertEqual(len(exported.json()), 3)
        self.assertTrue(all(len(item["lines"]) == 2 for item in exported.json()))

    async def test_list_detail_and_export_name_the_creator_of_manual_and_ai_journals(self):
        owner = await self.login("accountant@example.com")
        manual = await request(
            "POST", "/api/v1/journals/batch", cookies=owner, headers={**HEADERS, "idempotency-key": "manual-creator"},
            body={"journals": [self.journal("MANUAL-CREATOR", "1001", "4001")]},
        )
        self.assertEqual(manual.status_code, 201, manual.body)

        thread_id = "test-ai-journal-creator"
        with Session(self.engine) as db:
            db.add(AIAgentThread(id=thread_id, user_id=3, branch_id=1, title="Uji pembuat jurnal AI",
                                 status="READY_FOR_REVIEW", proposal_version=1))
            db.commit()
        store = DatabaseThreadStore(lambda: Session(self.engine), user_id=3, branch_id=1)
        proposal = JournalDraftPayload.model_validate(self.journal("AI-CREATOR", "1001", "4001"))
        saved = store.save(thread_id, 1, ["transaction-1"], [proposal])

        expected = {
            manual.json()["journalIds"][0]: ("MANUAL", 2, "Accountant"),
            saved["transaction-1"]["journal_id"]: ("AI_AGENT", 3, "Other"),
        }
        admin = await self.login("admin@example.com")
        listing = await request("GET", "/api/v1/journals", cookies=admin)
        self.assertEqual(listing.status_code, 200, listing.body)
        exported = await request("GET", "/api/v1/journals/export", cookies=admin)
        self.assertEqual(exported.status_code, 200, exported.body)
        for items in (listing.json()["items"], exported.json()):
            self.assertEqual({item["id"]: (item["source"], item["createdBy"], item["createdByName"])
                              for item in items}, expected)

        for journal_id, creator in expected.items():
            detail = await request("GET", f"/api/v1/journals/{journal_id}", cookies=admin)
            self.assertEqual(detail.status_code, 200, detail.body)
            self.assertEqual(tuple(detail.json()[key] for key in ("source", "createdBy", "createdByName")), creator)

    async def test_posted_totals_follow_filters_and_cover_all_pages(self):
        owner = await self.login("accountant@example.com")
        split = self.journal("TOTAL-SPLIT", "1001", "4001", "Penjualan contoh")
        split["lines"] = [
            {"accountCode": "1001", "debit": "100.10", "credit": "0.00"},
            {"accountCode": "1002", "debit": "25.15", "credit": "0.00"},
            {"accountCode": "4001", "debit": "0.00", "credit": "125.25"},
        ]
        sale = {**self.journal("TOTAL-SALE", "1001", "4001", "Penjualan contoh"), "transactionDate": "2026-11-20"}
        outside = {**self.journal("TOTAL-OUTSIDE", "1001", "4001"), "transactionDate": "2026-11-21"}
        draft = {**self.journal("TOTAL-DRAFT", "1001", "4001"), "transactionDate": "2026-11-20"}
        created = await request(
            "POST", "/api/v1/journals/batch", cookies=owner, headers={**HEADERS, "idempotency-key": "posted-totals"},
            body={"journals": [split, sale, outside, draft]},
        )
        self.assertEqual(created.status_code, 201, created.body)
        for journal_id in created.json()["journalIds"][:3]:
            posted = await request("POST", f"/api/v1/journals/{journal_id}/post", cookies=owner, headers=HEADERS)
            self.assertEqual(posted.status_code, 200, posted.body)

        base = "/api/v1/journals"
        period = "date_from=2026-11-19&date_to=2026-11-20"
        for query, amount, count in (
            (f"{period}&page=1&page_size=1", "225.25", 3),
            (f"{period}&page=2&page_size=1", "225.25", 3),
            (f"{period}&page=9&page_size=1", "225.25", 3),
            (period, "225.25", 3),
            (f"{period}&search=Penjualan", "225.25", 2),
            (f"{period}&account_code=1002", "125.25", 1),
            (f"{period}&status=DRAFT", "0.00", 1),
            (f"{period}&status=POSTED", "225.25", 2),
            (f"{period}&source=AI_AGENT", "0.00", 0),
            ("", "325.25", 4),
        ):
            with self.subTest(query=query):
                response = await request("GET", f"{base}?{query}", cookies=owner)
                self.assertEqual(response.status_code, 200, response.body)
                result = response.json()
                self.assertEqual((result["total"], result["postedTotalDebit"], result["postedTotalCredit"]),
                                 (count, amount, amount))

        first_page = (await request("GET", f"{base}?{period}&page_size=1", cookies=owner)).json()
        self.assertEqual([item["status"] for item in first_page["items"]], ["DRAFT"])
        self.assertEqual((first_page["draftCount"], first_page["postedCount"]), (1, 2))

    async def test_validation_ownership_update_post_and_delete(self):
        owner = await self.login("accountant@example.com")
        other = await self.login("other@example.com")
        admin = await self.login("admin@example.com")
        headers = {**HEADERS, "idempotency-key": "manual-one"}
        payload = {"journals": [self.journal("manual-001", "5001", "4001")]}
        created = await request("POST", "/api/v1/journals/batch", body=payload, cookies=owner, headers=headers)
        journal_id = created.json()["journalIds"][0]

        edit_payload = self.journal("MANUAL-002", "5001", "4001", "Diedit admin")
        denied = await request("PUT", f"/api/v1/journals/{journal_id}", body=edit_payload, cookies=other, headers=HEADERS)
        self.assertEqual(denied.status_code, 403)
        admin_edit = await request("PUT", f"/api/v1/journals/{journal_id}", body=edit_payload, cookies=admin, headers=HEADERS)
        self.assertEqual(admin_edit.status_code, 403)
        edited = await request("PUT", f"/api/v1/journals/{journal_id}", body=edit_payload, cookies=owner, headers=HEADERS)
        self.assertEqual(edited.status_code, 200, edited.body)
        self.assertEqual(edited.json()["transactionCode"], "MANUAL-002")
        self.assertEqual((edited.json()["createdBy"], edited.json()["createdByName"]), (2, "Accountant"))

        posted = await request("POST", f"/api/v1/journals/{journal_id}/post", cookies=owner, headers=HEADERS)
        self.assertEqual(posted.status_code, 200, posted.body)
        self.assertEqual(posted.json()["status"], "POSTED")
        self.assertEqual((posted.json()["createdBy"], posted.json()["createdByName"]), (2, "Accountant"))
        repeated = await request("POST", f"/api/v1/journals/{journal_id}/post", cookies=owner, headers=HEADERS)
        self.assertEqual(repeated.status_code, 200)
        locked = await request("PUT", f"/api/v1/journals/{journal_id}", body=edit_payload, cookies=owner, headers=HEADERS)
        self.assertEqual(locked.status_code, 409)

        bad_headers = {**HEADERS, "idempotency-key": "bad-batch"}
        bad = {"journals": [self.journal("", "9999", "4001")]}
        rejected = await request("POST", "/api/v1/journals/batch", body=bad, cookies=owner, headers=bad_headers)
        self.assertEqual(rejected.status_code, 422)

        draft_headers = {**HEADERS, "idempotency-key": "delete-me"}
        draft = await request("POST", "/api/v1/journals/batch", body={"journals": [self.journal("DELETE-ME", "5001", "4001")]}, cookies=owner, headers=draft_headers)
        draft_id = draft.json()["journalIds"][0]
        deleted = await request("DELETE", f"/api/v1/journals/{draft_id}", cookies=owner, headers=HEADERS)
        self.assertEqual(deleted.status_code, 204, deleted.body)
        missing = await request("GET", f"/api/v1/journals/{draft_id}", cookies=owner)
        self.assertEqual(missing.status_code, 404)

    async def test_rejects_account_used_on_both_debit_and_credit_sides(self):
        owner = await self.login("accountant@example.com")
        conflicting_payload = self.journal("SAME-ACCOUNT", "1001", "1001")

        rejected_create = await request(
            "POST",
            "/api/v1/journals/batch",
            body={"journals": [conflicting_payload]},
            cookies=owner,
            headers={**HEADERS, "idempotency-key": "same-account-create"},
        )
        self.assertEqual(rejected_create.status_code, 422, rejected_create.body)
        self.assertEqual(
            rejected_create.json()["detail"],
            "akun 1001 tidak boleh digunakan pada sisi debit dan kredit dalam jurnal yang sama.",
        )

        valid_payload = self.journal("VALID-JOURNAL", "1001", "4001")
        created = await request(
            "POST",
            "/api/v1/journals/batch",
            body={"journals": [valid_payload]},
            cookies=owner,
            headers={**HEADERS, "idempotency-key": "same-account-update"},
        )
        self.assertEqual(created.status_code, 201, created.body)
        journal_id = created.json()["journalIds"][0]

        rejected_update = await request(
            "PUT",
            f"/api/v1/journals/{journal_id}",
            body=conflicting_payload,
            cookies=owner,
            headers=HEADERS,
        )
        self.assertEqual(rejected_update.status_code, 422, rejected_update.body)

        unchanged = await request(
            "GET", f"/api/v1/journals/{journal_id}", cookies=owner
        )
        self.assertEqual(unchanged.status_code, 200, unchanged.body)
        self.assertEqual(
            [line["accountCode"] for line in unchanged.json()["lines"]],
            ["1001", "4001"],
        )

        with self.engine.begin() as connection:
            connection.exec_driver_sql(
                "UPDATE journal_details SET account_id = "
                "(SELECT id FROM accounts WHERE branch_id = 1 AND kode_akun = ?) "
                "WHERE journal_id = ? AND line_no = 2",
                ("1001", journal_id),
            )

        rejected_post = await request(
            "POST",
            f"/api/v1/journals/{journal_id}/post",
            cookies=owner,
            headers=HEADERS,
        )
        self.assertEqual(rejected_post.status_code, 422, rejected_post.body)

        still_draft = await request(
            "GET", f"/api/v1/journals/{journal_id}", cookies=owner
        )
        self.assertEqual(still_draft.status_code, 200, still_draft.body)
        self.assertEqual(still_draft.json()["status"], "DRAFT")


if __name__ == "__main__":
    unittest.main()
