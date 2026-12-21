"""Opt-in tests. USER_SECURITY_TEST_MYSQL_URL must point to a disposable MySQL server
with permission to create and drop temporary databases, without a database in the URL.
"""

from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
from tempfile import TemporaryDirectory
from threading import Barrier, Event, current_thread
import unittest
from unittest.mock import patch
from uuid import uuid4

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decode_token, hash_password
from app.database import seed_admin
from app.database.models.account import Account
from app.database.models.auth_session import AuthSession
from app.database.models.ai_agent_thread import AIAgentThread
from app.database.models.branch import Branch
from app.database.models.enums import UserRole
from app.database.models.journal import Journal
from app.database.models.journal_reference import JournalReference
from app.database.models.user import User
from app.database.session import get_db
from app.main import app
from app.services.ai_agent.graph.workflow import database_dependencies
from app.services.ai_agent.tools import SessionConflictError
from app.services.branches import service as branches
from app.services.auth import service as auth
from app.services.auth.schemas import LoginRequest
from app.services.journals.schemas import JournalDraftPayload
from app.services.users import service as users
from app.services.users.schemas import UserPasswordReset

MYSQL_URL = os.getenv("USER_SECURITY_TEST_MYSQL_URL")
PREVIOUS_REVISION = "f7b5d3a10c24"
REVISION = "a18e30c79f42"
PANARAMA_REVISION = "b62c1f30e874"
BRANCH_REVISION = "c04d2aa93f71"
REPORT_GROUP_REVISION = "d39f5c27aa18"
PREVIOUS_SALES_REVISION = "06bf43e1a2c8"
SALES_REVISION = "94c3e7b28a16"
ADMIN_PASSWORD = "Test admin passphrase 42"
OLD_PASSWORD = "Test accountant passphrase 71"
NEW_PASSWORD = "New accountant passphrase 63"


@unittest.skipUnless(MYSQL_URL, "Disposable MySQL test is opt-in")
class MySQLUserSecurityTests(unittest.TestCase):
    def setUp(self) -> None:
        url = make_url(MYSQL_URL)
        if url.drivername != "mysql+pymysql" or url.database:
            raise ValueError("Provide a mysql+pymysql URL without a database name.")
        server = create_engine(url, isolation_level="AUTOCOMMIT", hide_parameters=True)
        self.addCleanup(server.dispose)
        database = f"sia_test_users_{uuid4().hex}"
        with server.connect() as connection:
            connection.exec_driver_sql(f"CREATE DATABASE {database} CHARACTER SET utf8mb4")

        def drop_test_database() -> None:
            with server.connect() as connection:
                connection.exec_driver_sql(f"DROP DATABASE {database}")

        self.addCleanup(drop_test_database)
        self.engine = create_engine(
            url.set(database=database), hide_parameters=True,
            connect_args={"init_command": "SET innodb_lock_wait_timeout = 10"},
        )
        self.addCleanup(self.engine.dispose)
        self.config = Config()
        self.config.set_main_option(
            "script_location", (Path(__file__).resolve().parents[1] / "app/database/migrations").as_posix()
        )
        self.migrate(PREVIOUS_REVISION)
        with auth._attempts_lock:
            auth._attempts.clear()

    def migrate(self, revision: str, *, downgrade: bool = False) -> None:
        run = command.downgrade if downgrade else command.upgrade
        with patch("app.database.session.get_engine", return_value=self.engine):
            run(self.config, revision)

    def add_legacy_admin(self, email: str, *, active: bool) -> None:
        with self.engine.begin() as db:
            db.execute(
                text("INSERT INTO users (nama, email, role, status, password_hash) "
                     "VALUES ('Existing', :email, 'ADMIN', :status, 'existing-test-hash')"),
                {"email": email, "status": active},
            )

    def test_migration_with_existing_admin_and_downgrade(self) -> None:
        self.add_legacy_admin("admin@example.com", active=True)
        self.migrate(REVISION)
        with self.engine.connect() as db:
            self.assertEqual(db.scalar(text("SELECT admin_marker FROM users")), 1)
            self.assertEqual(db.scalar(text("SELECT version_num FROM alembic_version")), REVISION)
        with self.assertRaises(IntegrityError):
            self.add_legacy_admin("duplicate@example.com", active=True)
        with self.assertRaisesRegex(OperationalError, "ck_users_admin_active"), self.engine.begin() as db:
            db.execute(text("UPDATE users SET status = 0 WHERE role = 'ADMIN'"))
        self.migrate(PREVIOUS_REVISION, downgrade=True)
        columns = {column["name"] for column in inspect(self.engine).get_columns("users")}
        self.assertNotIn("admin_marker", columns)
        with self.engine.connect() as db:
            self.assertEqual(
                db.execute(text("SELECT email, status, password_hash FROM users")).one(),
                ("admin@example.com", 1, "existing-test-hash"),
            )
        self.migrate(REVISION)

    def test_migration_rejects_an_inactive_admin_before_ddl(self) -> None:
        self.add_legacy_admin("admin@example.com", active=False)
        self.assert_migration_conflict([("admin@example.com", 0)])

    def test_migration_rejects_multiple_admins_before_ddl(self) -> None:
        self.add_legacy_admin("admin@example.com", active=True)
        self.add_legacy_admin("other@example.com", active=False)
        self.assert_migration_conflict([("admin@example.com", 1), ("other@example.com", 0)])

    def assert_migration_conflict(self, expected: list[tuple[str, int]]) -> None:
        with self.assertRaisesRegex(RuntimeError, "Migrasi dihentikan"):
            self.migrate(REVISION)
        self.assertNotIn("admin_marker", {c["name"] for c in inspect(self.engine).get_columns("users")})
        with self.engine.connect() as db:
            self.assertEqual(db.scalar(text("SELECT version_num FROM alembic_version")), PREVIOUS_REVISION)
            self.assertEqual(db.execute(text("SELECT email, status FROM users ORDER BY email")).all(), expected)

    def test_parallel_seed_creates_one_admin_in_empty_database(self) -> None:
        self.migrate(REPORT_GROUP_REVISION)
        both_seeds_ready = Barrier(2, timeout=10)

        def hash_after_initial_check(password: str) -> str:
            both_seeds_ready.wait()
            return hash_password(password)

        def run_seed(email: str) -> str:
            with Session(self.engine) as db:
                try:
                    result = seed_admin.seed_admin(db, name="Administrator", email=email, password=ADMIN_PASSWORD)
                except seed_admin.SeedAdminConflictError:
                    return "conflict"
                return "created" if result.created else "existing"

        with patch.object(seed_admin, "hash_password", side_effect=hash_after_initial_check):
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(run_seed, ("one@example.com", "two@example.com"), timeout=20))
        self.assertCountEqual(results, ["created", "conflict"])
        with Session(self.engine) as db:
            self.assertEqual(db.scalars(select(User.role)).all(), [UserRole.ADMIN])

    def test_empty_database_does_not_seed_legacy_branch(self) -> None:
        self.migrate(PANARAMA_REVISION)
        with self.engine.connect() as db:
            self.assertEqual(db.scalar(text("SELECT COUNT(*) FROM branches")), 0)

    def test_prepare_panarama_assigns_legacy_journal_and_accountant(self) -> None:
        self.add_legacy_admin("admin@example.com", active=True)
        self.migrate(REVISION)
        with self.engine.begin() as db:
            db.execute(text(
                "INSERT INTO users (nama, email, role, status, password_hash) "
                "VALUES ('Accountant', 'accountant@example.com', 'ACCOUNTANT', 1, 'test-hash')"
            ))
            db.execute(text(
                "INSERT INTO accounts "
                "(kode_akun, nama_akun, kategori_akun, saldo_normal, status) "
                "VALUES ('1001', 'Kas', 'ASSET', 'DEBIT', 'ACTIVE'), "
                "('3001', 'Modal', 'EQUITY', 'CREDIT', 'ACTIVE')"
            ))
            journal_id = db.execute(text(
                "INSERT INTO journals (nomor_jurnal, tanggal, deskripsi, created_by) "
                "SELECT 'LEGACY-1', '2026-12-01', 'Legacy draft', id FROM users WHERE role='ADMIN'"
            )).lastrowid
            db.execute(text(
                "INSERT INTO journal_details (journal_id, line_no, kode_akun, debit, kredit) "
                "VALUES (:id, 1, '1001', 25, 0), (:id, 2, '3001', 0, 25)"
            ), {"id": journal_id})
        with self.assertRaisesRegex(RuntimeError, "stage02_prepare=1"):
            self.migrate(PANARAMA_REVISION)
        self.assertFalse(inspect(self.engine).has_table("branches"))

        self.config.cmd_opts = Namespace(x=["stage02_prepare=1"])
        self.migrate(PANARAMA_REVISION)
        with self.engine.connect() as db:
            branch = db.execute(text("SELECT id, code, name FROM branches")).one()
            self.assertEqual(tuple(branch[1:]), ("PANARAMA", "Panarama"))
            self.assertEqual(db.execute(text("SELECT role, branch_id FROM users ORDER BY id")).all(),
                             [("ADMIN", None), ("ACCOUNTANT", branch.id)])
            legacy = db.execute(text(
                "SELECT branch_id, status, nomor_jurnal FROM journals WHERE id=:id"
            ), {"id": journal_id}).one()
            self.assertEqual(legacy, (branch.id, "DRAFT", "LEGACY-1"))
            mapped = db.execute(text(
                "SELECT d.kode_akun, a.kode_akun FROM journal_details d "
                "JOIN accounts a ON a.id=d.account_id AND a.branch_id=d.branch_id ORDER BY d.line_no"
            )).all()
            self.assertEqual(mapped, [("1001", "1001"), ("3001", "3001")])
        with self.assertRaises(IntegrityError), self.engine.begin() as db:
            other_id = db.execute(text("INSERT INTO branches (code, name) VALUES ('OTHER', 'Other')")).lastrowid
            db.execute(text("UPDATE journal_details SET branch_id=:other WHERE journal_id=:id"),
                       {"other": other_id, "id": journal_id})

        self.migrate(REVISION, downgrade=True)
        self.assertFalse(inspect(self.engine).has_table("branches"))
        with self.engine.connect() as db:
            self.assertEqual(db.scalar(text("SELECT COUNT(*) FROM journal_details")), 2)

    def prepare_accounts(self) -> None:
        self.migrate(REPORT_GROUP_REVISION)
        with Session(self.engine) as db:
            self.admin_id = seed_admin.seed_admin(
                db, name="Admin", email="admin@example.com", password=ADMIN_PASSWORD,
            ).user.id
            branch = Branch(code="TEST", name="Test Branch")
            db.add(branch)
            db.flush()
            accountant = User(
                nama="Accountant", email="accountant@example.com", password_hash=hash_password(OLD_PASSWORD),
                role=UserRole.ACCOUNTANT, status=True, branch_id=branch.id,
            )
            db.add(accountant)
            db.commit()
            self.accountant_id = accountant.id

    def api_client(self, email: str | None = None) -> TestClient:
        client = self.enterContext(TestClient(app, base_url="https://testserver"))
        client.headers.update({"Origin": get_settings().cors_origins[0], "X-Requested-With": "XMLHttpRequest"})
        if email:
            password = ADMIN_PASSWORD if email == "admin@example.com" else OLD_PASSWORD
            response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
            self.assertEqual(response.status_code, 200, response.text)
        return client

    def test_stage02_two_branch_isolation_and_financial_reconciliation(self) -> None:
        self.migrate("head")

        def isolated_db():
            with Session(self.engine, autoflush=False, expire_on_commit=False) as db:
                yield db

        self.enterContext(patch.dict(app.dependency_overrides, {get_db: isolated_db}))
        with Session(self.engine) as db:
            seed_admin.seed_admin(db, name="Admin", email="admin@example.com", password=ADMIN_PASSWORD)
        admin = self.api_client("admin@example.com")
        base = "/api/v1"
        created = admin.post(f"{base}/branches", json={"code": " a ", "name": "Cabang A"})
        self.assertEqual(created.status_code, 201, created.text)
        a = created.json()["id"]
        b = admin.post(f"{base}/branches", json={"code": "B", "name": "Cabang B"}).json()["id"]
        self.assertEqual(admin.post(f"{base}/branches", json={"code": "A", "name": "Duplikat"}).status_code, 409)
        for name, branch in (("one", a), ("two", a), ("three", b)):
            response = admin.post(f"{base}/users", json={
                "name": name, "email": f"{name}@example.com", "role": "ACCOUNTANT",
                "password": OLD_PASSWORD, "branchId": branch,
            })
            self.assertEqual(response.status_code, 201, response.text)
            self.assertEqual(response.json()["branchId"], branch)
        first = self.api_client("one@example.com")
        colleague = self.api_client("two@example.com")
        second = self.api_client("three@example.com")
        self.assertEqual(first.get(f"{base}/branches/{b}").status_code, 404)
        self.assertEqual(first.get(f"{base}/branches").status_code, 403)

        for client, name in ((first, "Kas A"), (second, "Kas B")):
            for code, title, category, normal in (
                ("1101", name, "ASSET", "DEBIT"), ("3101", "Modal", "EQUITY", "CREDIT"),
                ("4101", "Pendapatan", "REVENUE", "CREDIT"),
            ):
                response = client.post(f"{base}/coa", json={
                    "kode_akun": code, "nama_akun": title, "kategori_akun": category,
                    "report_group": {
                        "ASSET": "ASET_LANCAR", "EQUITY": "MODAL",
                        "REVENUE": "PENJUALAN" if client is first else "PENGHASILAN_LAIN",
                    }[category],
                    "saldo_normal": normal, "status": "ACTIVE",
                })
                self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(first.get(f"{base}/coa/1101").json()["nama_akun"], "Kas A")
        self.assertEqual(second.get(f"{base}/coa/1101").json()["nama_akun"], "Kas B")
        self.assertEqual(first.get(f"{base}/coa", params={"branchId": b}).status_code, 403)
        self.assertEqual(admin.get(f"{base}/coa").json()["total"], 6)
        self.assertEqual(admin.get(f"{base}/coa/1101").status_code, 422)
        self.assertEqual(len(admin.get(f"{base}/coa/report-groups").json()), 15)
        groups = first.get(f"{base}/coa/report-groups", params={"kategori_akun": "REVENUE"}).json()
        self.assertEqual([item["value"] for item in groups],
                         ["PENJUALAN", "PENGHASILAN_OPERASIONAL_LAIN", "PENGHASILAN_LAIN"])
        self.assertEqual(groups[0]["label"], "Penjualan")
        group_filter = {"report_group": "PENJUALAN"}
        self.assertEqual(first.get(f"{base}/coa", params=group_filter).json()["total"], 1)
        self.assertEqual(second.get(f"{base}/coa", params=group_filter).json()["total"], 0)
        invalid_account = {"kode_akun": "5999", "nama_akun": "Uji", "kategori_akun": "EXPENSE",
                           "saldo_normal": "DEBIT", "status": "ACTIVE"}
        for invalid in ({}, {"report_group": None}, {"report_group": "BELUM_DIPETAKAN"},
                        {"report_group": "ASET_LANCAR"}):
            response = first.post(f"{base}/coa", json={**invalid_account, **invalid})
            self.assertEqual(response.status_code, 422, response.text)

        cash = {"journalCashBankAccountCodes": ["1101"], "dashboardCashAccountCodes": ["1101"],
                "dashboardCoverageStart": "2026-11-01"}
        self.assertEqual(first.put(f"{base}/branches/{a}/accounting-config", json=cash).status_code, 200)
        self.assertEqual(first.delete(f"{base}/coa/1101").status_code, 409)
        self.assertEqual(admin.put(f"{base}/branches/{a}/accounting-config", json=cash).status_code, 403)
        override = {"4101": {"category": "REVENUE", "code": "PENGHASILAN_LAIN", "label": "Pendapatan lain"}}
        self.assertEqual(first.put(f"{base}/branches/{a}/accounting-config",
                                  json={**cash, "dashboardAccountGroups": override}).status_code, 422)
        with Session(self.engine) as db:
            branch = db.get(Branch, a)
            branch.accounting_config = {**branch.accounting_config, "dashboard_account_groups": override}
            db.commit()
        saved = first.put(f"{base}/branches/{a}/accounting-config", json=cash)
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()["dashboardAccountGroups"], override)

        def lines(amount, credit="4101"):
            return [{"accountCode": "1101", "debit": amount, "credit": "0"},
                    {"accountCode": credit, "debit": "0", "credit": amount}]

        def batch(amount, code="SAME-NUMBER"):
            return {"journals": [{"transactionCode": code, "transactionDate": "2026-11-02",
                                  "description": "Test sale", "lines": lines(amount)}]}

        key = {"Idempotency-Key": "same-key"}
        journal_ids = []
        opening = {"openingDate": "2026-11-01", "description": "Opening", "lines": lines("10.00", "3101")}
        for client, amount in ((first, "100.00"), (second, "200.00")):
            response = client.post(f"{base}/journals/batch", json=batch(amount), headers=key)
            self.assertEqual(response.status_code, 201, response.text)
            journal_ids.append(response.json()["journalIds"][0])
            self.assertEqual(client.post(f"{base}/journals/batch", json=batch(amount), headers=key).json(), response.json())
            initial = client.post(f"{base}/opening-balance", json=opening)
            self.assertEqual(initial.status_code, 201, initial.text)
            self.assertEqual(client.post(f"{base}/opening-balance", json=opening).status_code, 409)
            posted = client.post(f"{base}/opening-balance/{initial.json()['journalId']}/post")
            self.assertEqual(posted.status_code, 200, posted.text)

        first_id, second_id = journal_ids
        self.assertEqual(first.get(f"{base}/journals/{second_id}").status_code, 404)
        self.assertEqual(first.get(f"{base}/journals", params={"branchId": b}).status_code, 403)
        self.assertEqual(colleague.get(f"{base}/journals/{first_id}").status_code, 200)
        self.assertEqual(colleague.post(f"{base}/journals/{first_id}/post").status_code, 403)
        for method, path, payload in (
            ("post", "/coa", {"kode_akun": "X", "nama_akun": "X", "kategori_akun": "ASSET", "report_group": "ASET_LANCAR", "saldo_normal": "DEBIT", "status": "ACTIVE"}),
            ("delete", "/coa/1101", None),
            ("post", "/journals/batch", batch("5.00")),
            ("put", f"/journals/{first_id}", batch("5.00")["journals"][0]),
            ("delete", f"/journals/{first_id}", None),
            ("post", f"/journals/{first_id}/post", None),
            ("post", "/opening-balance", opening),
        ):
            response = admin.request(method, base + path, json=payload, headers=key)
            self.assertEqual(response.status_code, 403, (path, response.text))
        self.assertEqual(admin.get(f"{base}/ai-agent/threads").status_code, 403)
        self.assertEqual(admin.get(f"{base}/opening-balance", params={"branchId": a}).status_code, 200)
        self.assertEqual(admin.get(f"{base}/journals").json()["total"], 4)

        for client, ident, revenue, cash_total in (
            (first, first_id, "100.00", "110.00"), (second, second_id, "200.00", "210.00"),
        ):
            posted = client.post(f"{base}/journals/{ident}/post")
            self.assertEqual(posted.status_code, 200, posted.text)
            dates = {"dateFrom": "2026-11-01", "dateTo": "2026-11-30"}
            profit = client.get(f"{base}/reports/profit-loss", params=dates).json()
            balance = client.get(f"{base}/reports/balance-sheet", params={"asOf": dates["dateTo"]}).json()
            ledger = client.get(f"{base}/ledger/export", params={**dates, "accountCode": "1101"}).json()
            self.assertEqual(profit["totalRevenue"], revenue)
            expected_group = "PENJUALAN" if client is first else "PENGHASILAN_LAIN"
            self.assertEqual(profit["revenue"][0]["reportGroup"], expected_group)
            self.assertTrue(balance["isBalanced"])
            self.assertEqual(balance["totalAssets"], cash_total)
            self.assertEqual(ledger["summary"]["closingBalance"], cash_total)
            journal_page = client.get(f"{base}/journals", params={
                "account_code": "1101", "date_from": dates["dateFrom"], "date_to": dates["dateTo"], "page_size": 1,
            })
            self.assertEqual(journal_page.status_code, 200, journal_page.text)
            summary = journal_page.json()
            self.assertEqual((len(summary["items"]), summary["postedTotalDebit"], summary["postedTotalCredit"]),
                             (1, cash_total, cash_total))
        all_journals = admin.get(f"{base}/journals", params={"branchId": "all", "page_size": 1}).json()
        self.assertEqual((all_journals["postedTotalDebit"], all_journals["postedTotalCredit"]), ("320.00", "320.00"))
        dash = first.get(f"{base}/dashboard", params={"period": "2026-11", "branchId": "all"}).json()
        self.assertEqual(dash["filters"]["branchId"], str(a))
        self.assertEqual(dash["kpis"]["cashBalance"]["value"], "110.00")
        sales = first.get(f"{base}/dashboard", params={"period": "2026-11", "categoryId": "REVENUE.PENJUALAN"})
        self.assertEqual(sales.status_code, 200, sales.text)
        self.assertEqual(sales.json()["revenueBreakdown"]["items"][0]["label"], "Penjualan")
        self.assertEqual(second.get(f"{base}/dashboard", params={"period": "2026-11"}).json()
                         ["kpis"]["cashBalance"]["status"], "MISSING_MAPPING")
        overview = admin.get(f"{base}/dashboard/branches-summary", params={"period": "2026-11"}).json()
        self.assertEqual([item["revenue"] for item in overview["items"]], ["100.00", "200.00"])

        reclassify = {
            "kode_akun": "4101", "nama_akun": "Pendapatan", "kategori_akun": "REVENUE",
            "saldo_normal": "CREDIT", "status": "ACTIVE", "report_group": "PENGHASILAN_OPERASIONAL_LAIN",
            "subkategori_akun": "Penjualan",
        }
        with self.assertNoLogs("uvicorn.error.app.services.coa.service", level="INFO"):
            denied = first.put(f"{base}/coa/4101", json=reclassify)
        self.assertEqual(denied.status_code, 409, denied.text)
        self.assertIn("confirmReportGroupChange", denied.json()["detail"])
        self.assertEqual(admin.put(f"{base}/coa/4101", json=reclassify).status_code, 403)
        with self.assertLogs("uvicorn.error.app.services.coa.service", level="INFO") as audit:
            updated = first.put(f"{base}/coa/4101", json={**reclassify, "confirmReportGroupChange": True})
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertIn(f"branch_id={a} account_id={updated.json()['accountId']}", audit.output[0])
        self.assertIn("old_group=PENJUALAN new_group=PENGHASILAN_OPERASIONAL_LAIN", audit.output[0])
        profit = first.get(f"{base}/reports/profit-loss", params=dates).json()
        self.assertEqual(profit["revenue"][0]["reportGroup"], "PENGHASILAN_OPERASIONAL_LAIN")
        self.assertEqual(profit["profit"], "100.00")
        self.assertEqual(second.get(f"{base}/coa/4101").json()["report_group"], "PENGHASILAN_LAIN")

        with self.assertRaises(IntegrityError), self.engine.begin() as db:
            db.execute(text("UPDATE journal_details SET account_id=(SELECT id FROM accounts "
                            "WHERE branch_id=:other AND kode_akun='1101') WHERE journal_id=:journal AND line_no=1"),
                       {"other": b, "journal": first_id})
        self.assertEqual(admin.patch(f"{base}/branches/{b}/status", json={"status": False}).status_code, 200)
        self.assertEqual(second.get(f"{base}/auth/session").status_code, 401)
        self.assertEqual(second.post(f"{base}/auth/refresh").status_code, 401)
        self.assertEqual(admin.get(f"{base}/reports/balance-sheet",
                                   params={"branchId": b, "asOf": "2026-11-30"}).json()["totalAssets"], "210.00")

    def test_stage03_backfill_scoped_aliases_and_enforces_report_group(self) -> None:
        self.migrate(BRANCH_REVISION)
        override = '{"dashboard_account_groups":{"0401":{"category":"REVENUE","code":"PENGHASILAN_LAIN","label":"Lain"}}}'
        with self.engine.begin() as db:
            db.execute(text("INSERT INTO branches (code,name,accounting_config) VALUES ('PANARAMA','Panarama',:config),"
                            "('OTHER','Other',:config)"), {"config": override})
            db.execute(text(
                "INSERT INTO accounts (branch_id,kode_akun,nama_akun,kategori_akun,subkategori_akun,saldo_normal,status) "
                "SELECT id,'0401','Penjualan','REVENUE',' retur_penjualan ','DEBIT','ACTIVE' FROM branches WHERE code='PANARAMA' "
                "UNION ALL SELECT id,'0401','Penjualan','REVENUE',NULL,'CREDIT','ACTIVE' FROM branches WHERE code='OTHER' "
                "UNION ALL SELECT id,'0501','Persediaan','ASSET','Harga Pokok Penjualan','DEBIT','ACTIVE' "
                "FROM branches WHERE code='PANARAMA'"
            ))
            query = text("SELECT id, updated_at FROM accounts ORDER BY id")
            timestamps = db.execute(query).all()
        self.migrate(REPORT_GROUP_REVISION)
        with self.engine.connect() as db:
            self.assertEqual(db.execute(query).all(), timestamps)
            self.assertEqual(db.execute(text(
                "SELECT b.code, a.kode_akun, a.report_group FROM accounts a JOIN branches b ON b.id=a.branch_id "
                "ORDER BY b.code, a.kode_akun"
            )).all(), [("OTHER", "0401", None), ("PANARAMA", "0401", "PENJUALAN_BERSIH"), ("PANARAMA", "0501", None)])
            self.assertEqual(db.scalar(text(
                "SELECT JSON_UNQUOTE(JSON_EXTRACT(accounting_config,'$.dashboard_account_groups.\"0401\".code')) "
                "FROM branches WHERE code='PANARAMA'"
            )), "PENGHASILAN_LAIN")
        for invalid in ("", "BELUM_DIPETAKAN", "ASET_LANCAR", "penjualan_bersih", "PENJUALAN_BERSIH "):
            with self.subTest(group=invalid), self.assertRaises(OperationalError) as caught, self.engine.begin() as db:
                db.execute(text("UPDATE accounts SET report_group=:value WHERE kode_akun='0401'"), {"value": invalid})
            self.assertEqual(caught.exception.orig.args[0], 3819)

    def test_sales_group_upgrade_and_downgrade_preserve_accounts_across_branches(self) -> None:
        self.migrate(PREVIOUS_SALES_REVISION)
        with self.engine.begin() as db:
            db.execute(text("INSERT INTO branches (code,name) VALUES ('SALES1','Sales 1'), ('SALES2','Sales 2')"))
            db.execute(text(
                "INSERT INTO accounts (branch_id,kode_akun,nama_akun,kategori_akun,report_group,saldo_normal,status,updated_at) "
                "SELECT id,'4101','Penjualan','REVENUE','PENJUALAN_BERSIH','CREDIT',"
                "IF(code='SALES1','ACTIVE','INACTIVE'),'2020-01-01' FROM branches WHERE code IN ('SALES1','SALES2') "
                "UNION ALL SELECT id,'4301','Lain','REVENUE','PENGHASILAN_LAIN','CREDIT','ACTIVE','2020-01-01' "
                "FROM branches WHERE code='SALES1' "
                "UNION ALL SELECT id,'4199','Belum dipetakan','REVENUE',NULL,'CREDIT','ACTIVE','2020-01-01' "
                "FROM branches WHERE code='SALES2'"
            ))
            query = text("SELECT id,branch_id,kode_akun,nama_akun,kategori_akun,status,updated_at,report_group "
                         "FROM accounts ORDER BY id")
            before = db.execute(query).all()

        self.migrate(SALES_REVISION)
        with self.engine.connect() as db:
            after = db.execute(query).all()
            self.assertEqual(
                [tuple(row) for row in after],
                [(*row[:-1], "PENJUALAN" if row.report_group == "PENJUALAN_BERSIH" else row.report_group) for row in before],
            )
            self.assertEqual(sum(row.report_group == "PENJUALAN" for row in after), 2)
        with self.assertRaisesRegex(OperationalError, "ck_accounts_report_group_category"), self.engine.begin() as db:
            db.execute(text("UPDATE accounts SET report_group='PENJUALAN_BERSIH' WHERE kode_akun='4101'"))

        self.migrate(PREVIOUS_SALES_REVISION, downgrade=True)
        with self.engine.connect() as db:
            self.assertEqual(db.execute(query).all(), before)
        with self.assertRaisesRegex(OperationalError, "ck_accounts_report_group_category"), self.engine.begin() as db:
            db.execute(text("UPDATE accounts SET report_group='PENJUALAN' WHERE kode_akun='4101'"))
        self.migrate(SALES_REVISION)
        with self.engine.connect() as db:
            self.assertEqual(db.execute(query).all(), after)

    def test_reassignment_revokes_old_session_and_keeps_thread_in_original_branch(self) -> None:
        self.prepare_accounts()
        self.migrate("head")
        checkpoint_dir = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.object(get_settings(), "ai_agent_checkpoint_path",
                                      Path(checkpoint_dir) / "checkpoints.sqlite"))
        with Session(self.engine) as db:
            actor = db.get(User, self.accountant_id)
            old_id = actor.branch_id
            destination = Branch(code="NEW", name="New Branch")
            db.add(destination)
            db.flush()
            destination_id = destination.id
            thread_id = str(uuid4())
            db.add(AIAgentThread(
                id=thread_id, user_id=self.accountant_id, branch_id=old_id, title="Old branch private thread",
                status="NEEDS_CLARIFICATION",
            ))
            legacy_cash = Account(branch_id=old_id, kode_akun="1099", nama_akun="Kas Studio Lama",
                                  kategori_akun="ASSET", report_group="ASET_LANCAR",
                                  saldo_normal="DEBIT", status="ACTIVE")
            legacy_sales = Account(branch_id=old_id, kode_akun="4199", nama_akun="Pendapatan Jasa Studio Lama",
                                   kategori_akun="REVENUE", report_group="PENJUALAN",
                                   saldo_normal="CREDIT", status="ACTIVE")
            db.add_all([legacy_cash, legacy_sales])
            db.flush()
            db.add(JournalReference(
                branch_id=old_id, source_journal_code="REF-STUDIO", description="Pendapatan jasa studio",
                lines=[{"account_id": legacy_cash.id, "account_code": "1099", "debit": "25.00", "credit": "0.00"},
                       {"account_id": legacy_sales.id, "account_code": "4199", "debit": "0.00", "credit": "25.00"}],
                content_hash="a" * 64, source_filename="ref.csv", status="ACTIVE", created_by=actor.id,
            ))
            db.commit()

        def isolated_db():
            with Session(self.engine, autoflush=False, expire_on_commit=False) as db:
                yield db

        self.enterContext(patch.dict(app.dependency_overrides, {get_db: isolated_db}))
        admin = self.api_client("admin@example.com")
        accountant = self.api_client("accountant@example.com")
        thread = f"/api/v1/ai-agent/threads/{thread_id}"
        base = f"/api/v1/users/{self.accountant_id}"
        assignment = {"name": "Accountant", "email": "accountant@example.com", "role": "ACCOUNTANT",
                      "status": "ACTIVE", "branchId": destination_id}
        self.assertEqual(admin.put(base, json=assignment).status_code, 409)

        with Session(self.engine) as db:
            db.get(AIAgentThread, thread_id).status = "CANCELLED"
            db.commit()
        self.assertEqual(admin.put(base, json=assignment).status_code, 200)
        self.assertEqual(accountant.get("/api/v1/auth/session").status_code, 401)
        self.assertEqual(accountant.post("/api/v1/auth/refresh").status_code, 401)
        new_session = self.api_client("accountant@example.com")
        self.assertEqual(new_session.get(thread).status_code, 404)
        self.assertEqual(new_session.get("/api/v1/ai-agent/threads").json()["total"], 0)
        with Session(self.engine) as db:
            self.assertEqual(db.get(AIAgentThread, thread_id).branch_id, old_id)
        deps = database_dependencies(lambda: Session(self.engine), self.accountant_id, destination_id)
        proposal = JournalDraftPayload(
            transactionDate="2026-11-02", description="AI journal",
            lines=[{"accountCode": "1001", "debit": "25", "credit": "0"},
                   {"accountCode": "4101", "debit": "0", "credit": "25"}],
        )
        with self.assertRaises(SessionConflictError):
            deps.store.save(thread_id, 0, ["transaction"], [proposal])
        with self.assertRaises(SessionConflictError):
            deps.store.ensure(thread_id, "Unrelated branch")
        self.assertEqual(deps.reference_lookup.find(
            "Pendapatan jasa studio", {"payment": "CASH"},
            [{"role_id": "funds", "purpose": "kas", "category": "ASSET"},
             {"role_id": "sales", "purpose": "pendapatan jasa", "category": "REVENUE"}],
            {"funds": [{"code": "1099"}], "sales": [{"code": "4199"}]},
        ), [])
        new_thread = str(uuid4())
        with Session(self.engine) as db:
            db.add_all([
                Account(branch_id=old_id, kode_akun="1001", nama_akun="Kas Lama",
                        kategori_akun="ASSET", saldo_normal="DEBIT", status="ACTIVE"),
                Account(branch_id=destination_id, kode_akun="1001", nama_akun="Kas Baru",
                        kategori_akun="ASSET", saldo_normal="DEBIT", status="ACTIVE"),
                Account(branch_id=destination_id, kode_akun="4101", nama_akun="Pendapatan",
                        kategori_akun="REVENUE", saldo_normal="CREDIT", status="ACTIVE"),
                AIAgentThread(id=new_thread, user_id=self.accountant_id, branch_id=destination_id,
                              title="Ready", status="READY_FOR_REVIEW", proposal_version=1),
            ])
            db.commit()
        self.assertEqual([candidate.name for candidate in deps.accounts.search_active_accounts("1001")], ["Kas Baru"])
        saved = deps.store.save(new_thread, 1, ["transaction"], [proposal])
        with Session(self.engine) as db:
            draft = db.get(Journal, saved["transaction"]["journal_id"])
            self.assertEqual((draft.branch_id, draft.status.value), (destination_id, "DRAFT"))
            self.assertEqual([detail.account.nama_akun for detail in draft.details], ["Kas Baru", "Pendapatan"])

    def test_deactivation_blocks_a_posting_waiting_for_the_branch_lock(self) -> None:
        self.prepare_accounts()
        with Session(self.engine) as db:
            branch_id = db.get(User, self.accountant_id).branch_id
            journal_id = db.execute(text(
                "INSERT INTO journals (branch_id, nomor_jurnal, tanggal, deskripsi, created_by) "
                "VALUES (:branch, 'DRAFT-POST', '2026-11-01', 'Draft', :owner)"
            ), {"branch": branch_id, "owner": self.accountant_id}).lastrowid
            db.commit()

        waiting = Event()

        def observe_branch_lock(connection, cursor, statement, params, context, executemany):
            if current_thread().name.startswith("posting") and "FROM branches" in statement and "FOR UPDATE" in statement:
                waiting.set()

        def post():
            from fastapi import HTTPException
            from app.services.journals.service import post_journal

            with Session(self.engine) as db:
                actor = db.get(User, self.accountant_id)
                try:
                    post_journal(db, journal_id, actor)
                except HTTPException as exc:
                    return exc.status_code

        event.listen(self.engine, "before_cursor_execute", observe_branch_lock)
        self.addCleanup(event.remove, self.engine, "before_cursor_execute", observe_branch_lock)
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="posting") as pool, Session(self.engine) as db:
            db.get(Branch, branch_id, with_for_update=True)
            posting = pool.submit(post)
            self.assertTrue(waiting.wait(10))
            branches.set_status(db, branch_id, False)
            self.assertEqual(posting.result(timeout=15), 401)
        with self.engine.connect() as db:
            self.assertEqual(db.scalar(text("SELECT status FROM journals WHERE id=:id"), {"id": journal_id}), "DRAFT")

    def login(self, *, preload_user: bool = False):
        with Session(self.engine, expire_on_commit=False) as db:
            # Keep a reference in the identity map to exercise the fresh locking read.
            cached_user = db.get(User, self.accountant_id) if preload_user else None
            payload = LoginRequest(email="accountant@example.com", password=OLD_PASSWORD)
            result = auth.login(db, payload, "198.51.100.90")
            self.assertTrue(cached_user is None or result.user is cached_user)
            return result

    def reset(self) -> None:
        with Session(self.engine) as db:
            users.reset_password(
                db, self.accountant_id, actor_id=self.admin_id,
                payload=UserPasswordReset(
                    adminPassword=ADMIN_PASSWORD, newPassword=NEW_PASSWORD, confirmPassword=NEW_PASSWORD,
                ),
            )

    def refresh(self, token: str):
        with Session(self.engine) as db:
            return auth.refresh(db, token)

    def watch_user_lock(self, worker: str) -> Event:
        acquiring_lock = Event()

        def before_execute(connection, cursor, statement, params, context, executemany) -> None:
            if (
                current_thread().name.startswith(worker)
                and "FOR UPDATE" in statement
                and (("users.id" in statement and self.accountant_id in params.values())
                     or "FROM branches" in statement)
            ):
                acquiring_lock.set()

        event.listen(self.engine, "before_cursor_execute", before_execute)
        self.addCleanup(event.remove, self.engine, "before_cursor_execute", before_execute)
        return acquiring_lock

    def assert_revoked(self, access_token: str, refresh_token: str) -> None:
        sid = decode_token(access_token, "access")["sid"]
        with Session(self.engine) as db:
            session = db.scalar(select(AuthSession).where(AuthSession.session_id == sid))
            self.assertIsNotNone(session.revoked_at)
        with self.assertRaises(auth.InvalidSessionError):
            self.refresh(refresh_token)

    def test_reset_revokes_old_login_that_already_verified_password(self) -> None:
        self.prepare_accounts()
        password_verified = Event()
        continue_login = Event()
        reset_lock = self.watch_user_lock("reset")
        verify_password = auth.verify_password

        def pause_login(password: str, password_hash: str) -> bool:
            valid = verify_password(password, password_hash)
            password_verified.set()
            self.assertTrue(continue_login.wait(10))
            return valid

        with (
            patch.object(auth, "verify_password", side_effect=pause_login),
            ThreadPoolExecutor(max_workers=1, thread_name_prefix="login") as logins,
            ThreadPoolExecutor(max_workers=1, thread_name_prefix="reset") as resets,
        ):
            login = logins.submit(self.login)
            try:
                self.assertTrue(password_verified.wait(10))
                reset = resets.submit(self.reset)
                self.assertTrue(reset_lock.wait(10))
            finally:
                continue_login.set()
            token = login.result(timeout=15)
            reset.result(timeout=15)
        self.assert_revoked(token.access_token, token.refresh_token)

    def test_reset_wins_against_waiting_old_login_and_refresh(self) -> None:
        self.prepare_accounts()
        session = self.login()
        login_lock = self.watch_user_lock("login")
        refresh_lock = self.watch_user_lock("refresh")
        revoked = Event()
        continue_reset = Event()
        revoke = users._revoke_active_sessions

        def pause_reset(db: Session, user_id: int) -> None:
            revoke(db, user_id)
            revoked.set()
            self.assertTrue(continue_reset.wait(10))

        with (
            patch.object(users, "_revoke_active_sessions", side_effect=pause_reset),
            ThreadPoolExecutor(max_workers=1) as resets,
            ThreadPoolExecutor(max_workers=1, thread_name_prefix="login") as logins,
            ThreadPoolExecutor(max_workers=1, thread_name_prefix="refresh") as refreshes,
        ):
            reset = resets.submit(self.reset)
            try:
                self.assertTrue(revoked.wait(10))
                login = logins.submit(self.login, preload_user=True)
                refresh = refreshes.submit(self.refresh, session.refresh_token)
                self.assertTrue(login_lock.wait(10))
                self.assertTrue(refresh_lock.wait(10))
            finally:
                continue_reset.set()
            reset.result(timeout=15)
            with self.assertRaises(auth.InvalidCredentialsError):
                login.result(timeout=15)
            with self.assertRaises(auth.InvalidSessionError):
                refresh.result(timeout=15)
        self.assert_revoked(session.access_token, session.refresh_token)

    def test_reset_revokes_session_rotated_by_a_refresh_already_in_progress(self) -> None:
        self.prepare_accounts()
        session = self.login()
        reset_lock = self.watch_user_lock("reset")
        rotating = Event()
        continue_refresh = Event()
        generate_refresh = auth.generate_refresh_token

        def pause_refresh(*args, **kwargs):
            rotating.set()
            self.assertTrue(continue_refresh.wait(10))
            return generate_refresh(*args, **kwargs)

        with (
            patch.object(auth, "generate_refresh_token", side_effect=pause_refresh),
            ThreadPoolExecutor(max_workers=1, thread_name_prefix="reset") as resets,
            ThreadPoolExecutor(max_workers=1) as refreshes,
        ):
            refresh = refreshes.submit(self.refresh, session.refresh_token)
            try:
                self.assertTrue(rotating.wait(10))
                reset = resets.submit(self.reset)
                self.assertTrue(reset_lock.wait(10))
            finally:
                continue_refresh.set()
            rotated = refresh.result(timeout=15)
            reset.result(timeout=15)
        self.assert_revoked(rotated.access_token, rotated.refresh_token)
