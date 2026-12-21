from contextlib import contextmanager
from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateIndex, CreateTable

from app.core.config import DashboardAccountGroup, get_settings
from app.core.security import hash_password
from app.database.base import Base
from app.database.models.account import Account
from app.database.models.branch import Branch
from app.database.models.ai_agent_thread import AIAgentThread
from app.database.models.auth_session import AuthSession
from app.database.models.enums import JournalStatus, JournalType, UserRole
from app.database.models.journal import Journal, JournalDetail
from app.database.models.user import User
from app.database.session import get_db
from app.main import app
from app.middleware.authentication import authenticate
from app.services.dashboard.service import _calendar
from app.services.reports import service as reports
from tests.test_reports import BROWSER_HEADERS
from tests.branch_fixtures import account_id, create_sqlite_schema


DASHBOARD = "/api/v1/dashboard"
OCTOBER = {"period": "2026-10"}


class DashboardApiTests(TestCase):
    def make_engine(self):
        return create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False},
                             poolclass=StaticPool)

    def setUp(self):
        self.engine = self.make_engine()
        self.addCleanup(self.engine.dispose)
        models = (User, AuthSession, Account, Journal, JournalDetail, AIAgentThread)
        if self.engine.dialect.name == "mysql":
            tables = [model.__table__ for model in (Branch, *models)]
            Base.metadata.create_all(self.engine, tables=tables)
            self.addCleanup(Base.metadata.drop_all, self.engine, tables=tables)
        else:
            create_sqlite_schema(self.engine, *models)

        def isolated_db():
            with Session(self.engine, autoflush=False, expire_on_commit=False) as db:
                yield db

        self.enterContext(patch.dict(app.dependency_overrides, {get_db: isolated_db}))
        self.enterContext(patch("app.services.dashboard.service.business_date", return_value=date(2026, 12, 14)))
        settings = get_settings()
        self.enterContext(patch.object(settings, "business_name", "Perusahaan Contoh"))
        fixture_config = {
            "dashboard_coverage_start": "2026-09-01",
            "dashboard_cash_account_codes": ["1101", "1102"],
            "dashboard_account_groups": {
                "4101": {"category": "REVENUE", "code": "PENJUALAN_PRODUK", "label": "Penjualan Produk"},
                "4102": {"category": "REVENUE", "code": "JASA_LAYANAN", "label": "Jasa Layanan"},
                "1301": {"category": "ASSET", "code": "PERSEDIAAN", "label": "Persediaan"},
            },
        }
        self.client = self.enterContext(TestClient(app, base_url="https://testserver"))
        self.actor = SimpleNamespace(id=1, branch_id=1, role=UserRole.ACCOUNTANT, status=True)
        with Session(self.engine) as db:
            branch = db.get(Branch, 1)
            if branch is None:
                branch = Branch(id=1, name="Test Branch", code="TEST")
                db.add(branch)
                db.flush()
            branch.accounting_config = fixture_config
            db.add_all([
                User(id=1, nama="Akuntan", email="dashboard@example.com", password_hash="fixture",
                     role=UserRole.ACCOUNTANT, branch_id=1, status=True),
                User(id=2, nama="Admin", email="dashboard-admin@example.com", password_hash="fixture",
                     role=UserRole.ADMIN, status=True),
            ])
            for code, name, category, group, normal in (
                ("1101", "Kas", "ASSET", "ASET_LANCAR", "DEBIT"),
                ("1102", "Bank", "ASSET", "ASET_LANCAR", "DEBIT"),
                ("1201", "Piutang Usaha", "ASSET", "ASET_LANCAR", "DEBIT"),
                ("1301", "Persediaan", "ASSET", "ASET_LANCAR", "DEBIT"),
                ("3101", "Modal", "EQUITY", "MODAL", "CREDIT"),
                ("4101", "Penjualan Produk", "REVENUE", "PENJUALAN", "CREDIT"),
                ("4102", "Pendapatan Jasa", "REVENUE", "PENGHASILAN_LAIN", "CREDIT"),
                ("4201", "Potongan", "REVENUE", "PENGHASILAN_OPERASIONAL_LAIN", "DEBIT"),
                ("5101", "Harga Pokok Penjualan", "EXPENSE", "HPP", "DEBIT"),
                ("6101", "Beban Administrasi", "EXPENSE", "BEBAN_OPERASIONAL", "DEBIT"),
                ("6201", "Beban Belum Dipetakan", "EXPENSE", None, "DEBIT"),
            ):
                db.add(Account(branch_id=1, kode_akun=code, nama_akun=name, kategori_akun=category, report_group=group,
                               saldo_normal=normal, status="INACTIVE" if code == "1102" else "ACTIVE"))
            db.commit()
        self.sequence = 0

    def journal(self, day, lines, *, kind=JournalType.GENERAL, status=JournalStatus.POSTED):
        self.sequence += 1
        with Session(self.engine) as db:
            journal = Journal(branch_id=1, nomor_jurnal=f"DASH-{self.sequence}", tanggal=date.fromisoformat(day),
                              deskripsi=f"Jurnal {self.sequence}", jenis_jurnal=kind, status=status, created_by=1)
            journal.details = [
                JournalDetail(line_no=index, account_id=account_id(db, code), branch_id=1, debit=Decimal(debit), kredit=Decimal(credit))
                for index, (code, debit, credit) in enumerate(lines, 1)
            ]
            db.add(journal)
            db.flush()
            journal_id = journal.id
            db.commit()
            return journal_id

    @contextmanager
    def branch_config(self, **updates):
        with Session(self.engine) as db:
            branch = db.get(Branch, 1)
            original = branch.accounting_config
            branch.accounting_config = {**original, **updates}
            db.commit()
        try:
            yield
        finally:
            with Session(self.engine) as db:
                db.get(Branch, 1).accounting_config = original
                db.commit()

    def base_journals(self):
        self.journal("2026-09-01", [("1101", "20000", "0"), ("1102", "30000", "0"),
                                    ("1301", "60000", "0"), ("3101", "0", "110000")], kind=JournalType.OPENING)
        self.sale = self.journal("2026-10-05", [("1102", "100000", "0"), ("5101", "60000", "0"),
                                               ("4101", "0", "100000"), ("1301", "0", "60000")])
        self.transfer = self.journal("2026-10-06", [("1101", "20000", "0"), ("1102", "0", "20000")])
        self.journal("2026-10-07", [("6101", "15000", "0"), ("1101", "0", "15000")])
        self.credit = self.journal("2026-10-08", [("1201", "25000", "0"), ("4102", "0", "25000")])
        self.journal("2026-10-09", [("1101", "90000", "0"), ("4101", "0", "90000")], status=JournalStatus.DRAFT)

    def response(self, path=DASHBOARD, params=None):
        with patch.dict(app.dependency_overrides, {authenticate: lambda: self.actor}):
            return self.client.get(path, params=params)

    def read(self, path=DASHBOARD, params=None):
        response = self.response(path, params)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_prd_fixture_reconciles_reports_and_ledger(self):
        self.base_journals()
        dashboard = self.read(params=OCTOBER)
        kpis = dashboard["kpis"]
        filters = {"dateFrom": "2026-10-01", "dateTo": "2026-10-31"}
        profit_loss = self.read("/api/v1/reports/profit-loss", filters)
        balance = self.read("/api/v1/reports/balance-sheet", {"asOf": "2026-10-31"})
        self.assertEqual([kpis[key]["value"] for key in ("totalRevenue", "totalExpenses", "netProfit", "cashBalance")],
                         ["125000.00", "75000.00", "50000.00", "135000.00"])
        self.assertEqual([kpis[key]["value"] for key in ("totalRevenue", "totalExpenses", "netProfit")],
                         [profit_loss[key] for key in ("totalRevenue", "totalExpenses", "profit")])
        report_groups = {
            f"{row['category']}.{row['reportGroup']}": row["amount"]
            for row in profit_loss["subtotals"] if Decimal(row["amount"])
        }
        chart_groups = {
            row["id"]: row["amount"] for widget in ("expenseComposition", "revenueBreakdown")
            for row in dashboard[widget]["items"]
        }
        self.assertEqual(chart_groups, report_groups)
        self.assertEqual((balance["totalAssets"], balance["totalEquity"]), ("160000.00", "160000.00"))
        cash_balances = {
            code: self.read("/api/v1/ledger", {"accountCode": code, **filters})["summary"]["closingBalance"]
            for code in ("1101", "1102")
        }
        self.assertEqual(Decimal(kpis["cashBalance"]["value"]), sum(map(Decimal, cash_balances.values())))
        self.assertEqual(dashboard["topAccounts"]["items"][0]["amount"], cash_balances["1102"])
        self.assertEqual(balance["assets"][-1], {
            "accountCode": None, "accountName": "Saldo Akun Nonaktif", "reportGroup": "ASET_LANCAR",
            "amount": cash_balances["1102"],
        })

        points = dashboard["cashFlow"]["points"]
        self.assertEqual((len(points), points[0]["period"], dashboard["cashFlow"]["basis"]),
                         (12, "2025-11", "NET_PER_JOURNAL"))
        self.assertTrue(all(point["status"] == "NO_DATA" and point["closingBalance"] is None for point in points[:10]))
        self.assertEqual([points[-2][key] for key in ("openingImpact", "cashIn", "cashOut", "closingBalance")],
                         ["50000.00", "0.00", "0.00", "50000.00"])
        self.assertEqual([points[-1][key] for key in ("openingBalance", "cashIn", "cashOut", "closingBalance")],
                         ["50000.00", "100000.00", "15000.00", "135000.00"])
        self.assertEqual(kpis["cashBalance"]["comparison"], {
            "previousValue": "50000.00", "delta": "85000.00", "changePct": "170.00",
            "direction": "UP", "status": "AVAILABLE", "reasonCode": None,
        })
        self.assertEqual(kpis["totalRevenue"]["comparison"]["reasonCode"], "NON_POSITIVE_BASE")
        self.assertEqual(len(kpis["netProfit"]["sparkline"]), 6)
        self.assertEqual([point["value"] for point in kpis["netProfit"]["sparkline"][-2:]], ["0.00", "50000.00"])
        self.assertEqual(dashboard["expenseComposition"]["items"][0]["sharePct"], "80.00")
        self.assertEqual(dashboard["topAccounts"]["shareBasis"], "TOP_ASSET_ACCOUNTS")
        self.assertEqual(dashboard["topAccounts"]["totalAmount"], "160000.00")
        assets = dashboard["topAccounts"]["items"]
        self.assertEqual([row["accountCode"] for row in assets], ["1102", "1101", "1201"])
        self.assertEqual([row["sharePct"] for row in assets], ["68.75", "15.63", "15.63"])
        self.assertEqual([dashboard["metadata"][key] for key in
                          ("profitLossJournalCount", "balanceSheetJournalCount", "transactionMatchCount")], [3, 5, 4])
        rows = {row["journalId"]: row for row in dashboard["recentTransactions"]["items"]}
        self.assertEqual([rows[self.sale][key] for key in ("amount", "amountBasis", "journalTotalDebit", "cashDirection")],
                         ["100000.00", "NET_CASH_MOVEMENT", "160000.00", "IN"])
        self.assertEqual([rows[self.credit][key] for key in ("amount", "amountBasis", "netCashMovement", "cashDirection")],
                         ["25000.00", "JOURNAL_DEBIT_TOTAL", "0.00", "NONE"])
        self.assertEqual(rows[self.transfer]["cashDirection"], "TRANSFER")
        november = self.read(params={"period": "2026-11"})
        self.assertEqual(november["cashFlow"]["points"][-1]["cashIn"], "0.00")
        self.assertEqual(november["kpis"]["cashBalance"]["value"], "135000.00")

    def test_category_filter_selects_full_journal_and_keeps_totals(self):
        self.base_journals()
        filters = self.read(f"{DASHBOARD}/filters")
        self.assertEqual(filters["defaultPeriod"], "2026-12")
        self.assertFalse(filters["branchFilterEnabled"])
        options = {item["id"]: item["appliesTo"] for item in filters["categories"]}
        self.assertEqual(options["EXPENSE.HPP"], ["expenseComposition", "recentTransactions"])
        self.assertEqual(options["ASSET.ASET_LANCAR"], ["recentTransactions"])
        dashboard = self.read(params={**OCTOBER, "categoryId": "EXPENSE.HPP"})
        self.assertEqual(dashboard["expenseComposition"]["selectedGroupId"], "EXPENSE.HPP")
        self.assertEqual(dashboard["revenueBreakdown"]["selectedGroupId"], None)
        self.assertEqual(dashboard["kpis"]["totalRevenue"]["value"], "125000.00")
        [sale] = dashboard["recentTransactions"]["items"]
        self.assertEqual(sale["categories"], ["EXPENSE.HPP", "REVENUE.PENJUALAN"])
        self.assertEqual(sale["journalId"], self.sale)
        limited = self.read(params={**OCTOBER, "transactionLimit": 1})
        self.assertEqual(limited["metadata"]["transactionMatchCount"], 4)
        self.assertEqual([row["journalId"] for row in limited["recentTransactions"]["items"]], [self.credit])
        inventory = self.journal("2026-10-10", [("1301", "20", "0"), ("1101", "0", "20")])
        asset = self.read(params={**OCTOBER, "categoryId": "ASSET.ASET_LANCAR"})
        self.assertEqual([row["journalId"] for row in asset["recentTransactions"]["items"]], [inventory])

    def test_invalid_cash_mapping_leaves_other_widgets_available(self):
        self.base_journals()
        for codes in ([], ["1101", "1101"], ["3101"], ["unknown"]):
            with self.subTest(codes=codes), self.branch_config(dashboard_cash_account_codes=codes):
                dashboard = self.read(params=OCTOBER)
                self.assertEqual(dashboard["kpis"]["cashBalance"]["status"], "MISSING_MAPPING")
                self.assertEqual(dashboard["cashFlow"]["points"][-1]["reasonCode"], "CASH_MAPPING_REQUIRED")
                self.assertIsNone(dashboard["cashFlow"]["points"][-1]["closingBalance"])
                self.assertEqual(dashboard["kpis"]["totalRevenue"]["value"], "125000.00")
                self.assertEqual(dashboard["recentTransactions"]["items"][0]["cashDirection"], "UNKNOWN")
                self.assertIsNone(dashboard["recentTransactions"]["items"][0]["netCashMovement"])

    def test_signed_and_unmapped_rows_preserve_report_totals(self):
        self.base_journals()
        self.journal("2026-10-10", [("4201", "0.01", "0"), ("1101", "0", "0.01")])
        self.journal("2026-10-11", [("6201", "0.01", "0"), ("1101", "0", "0.01")])
        dashboard = self.read(params={**OCTOBER, "categoryId": "EXPENSE.BELUM_DIPETAKAN"})
        breakdown = dashboard["revenueBreakdown"]
        self.assertEqual(breakdown["renderMode"], "SIGNED_BAR")
        self.assertEqual(breakdown["totalAmount"], "124999.99")
        self.assertEqual({row["id"]: row["amount"] for row in breakdown["items"]}["REVENUE.PENGHASILAN_OPERASIONAL_LAIN"], "-0.01")
        self.assertTrue(all(row["sharePct"] is None for row in breakdown["items"]))
        self.assertEqual(dashboard["metadata"]["unmappedAccountCounts"], {"revenue": 0, "expenses": 1})
        [transaction] = dashboard["recentTransactions"]["items"]
        self.assertEqual(transaction["categories"], ["EXPENSE.BELUM_DIPETAKAN"])
        self.assertEqual(dashboard["expenseComposition"]["totalAmount"], "75000.01")
        self.assertEqual(dashboard["kpis"]["cashBalance"]["value"], "134999.98")

    def test_partial_and_unverified_coverage(self):
        with self.branch_config(dashboard_coverage_start=None):
            empty = self.read(params=OCTOBER)
            self.assertEqual(empty["metadata"]["coverageSource"], "UNKNOWN")
            self.assertIsNone(empty["kpis"]["netProfit"]["value"])
            self.journal("2026-09-15", [("1101", "100", "0"), ("4101", "0", "100")])
            self.journal("2026-10-02", [("1101", "120", "0"), ("4101", "0", "120")])
            dashboard = self.read(params=OCTOBER)
            card = dashboard["kpis"]["totalRevenue"]
            self.assertEqual(dashboard["metadata"]["coverageSource"], "FIRST_POSTED_JOURNAL")
            self.assertEqual(card["sparkline"][-2]["status"], "PARTIAL_DATA")
            self.assertEqual(card["sparkline"][-2]["value"], "100.00")
            self.assertEqual(card["comparison"]["previousValue"], "100.00")
            self.assertEqual(card["comparison"]["reasonCode"], "COMPARISON_COVERAGE_UNVERIFIED")
            self.assertIsNone(card["comparison"]["delta"])
            self.assertEqual(self.read(params={"period": "2026-11"})["kpis"]["totalRevenue"]["value"], "0.00")

    def test_calendar_partial_comparison_and_month_bounds(self):
        self.base_journals()
        self.journal("2026-11-14", [("1101", "300", "0"), ("4101", "0", "300")])
        self.journal("2026-11-15", [("1101", "600", "0"), ("4101", "0", "600")])
        self.journal("2026-12-14", [("1101", "400", "0"), ("4101", "0", "400")])
        self.journal("2026-12-15", [("1101", "900", "0"), ("4101", "0", "900")])
        data = self.read()
        self.assertTrue(data["period"]["isPartialMonth"])
        self.assertEqual(data["period"]["comparison"]["dateTo"], "2026-11-14")
        comparison = data["kpis"]["totalRevenue"]["comparison"]
        self.assertEqual((comparison["previousValue"], comparison["delta"], comparison["changePct"]),
                         ("300.00", "100.00", "33.33"))
        self.assertEqual(data["kpis"]["cashBalance"]["value"], "136300.00")
        self.assertEqual(data["kpis"]["cashBalance"]["comparison"]["previousValue"], "135300.00")
        leap, months, comparable = _calendar("2028-02", date(2028, 3, 31))
        self.assertEqual(leap.date_to, date(2028, 2, 29))
        self.assertEqual(months[0].date_from, date(2027, 3, 1))
        self.assertTrue(comparable)
        with patch("app.services.dashboard.service.business_date", return_value=date(2027, 3, 30)):
            mismatch = self.read()
        self.assertEqual(mismatch["period"]["comparison"]["dateTo"], "2027-02-28")
        self.assertEqual(mismatch["kpis"]["netProfit"]["comparison"]["reasonCode"], "COMPARISON_LENGTH_MISMATCH")

    def test_auth_filters_openapi_and_ai_ownership(self):
        self.assertEqual(self.client.get(DASHBOARD).status_code, 401)
        self.assertEqual(self.client.get(f"{DASHBOARD}/filters").status_code, 401)
        with patch.object(self.actor, "role", SimpleNamespace(value="VIEWER")):
            self.assertEqual(self.response().status_code, 403)
        for params in ({"period": "2026-1"}, {"period": "2027-01"}, {"period": "0000-01"}, {"branchId": "0"},
                       {"categoryId": "UNKNOWN"}, {"transactionLimit": 21}, {"transactionLimit": 0}):
            with self.subTest(params=params):
                self.assertEqual(self.response(params=params).status_code, 422)
        with patch.object(reports, "get_balance_sheet", side_effect=reports.ReportDataIntegrityError("fixture")):
            self.assertEqual(self.response().status_code, 409)
        self.assertEqual(self.read()["recentAiActivity"]["status"], "NO_DATA")
        event_time = datetime(2026, 12, 14, 10, 15)
        with Session(self.engine) as db:
            db.add_all([AIAgentThread(branch_id=1, id="owned", user_id=1, title="Fixture private text", status="DRAFT_SAVED",
                                     updated_at=event_time),
                        AIAgentThread(branch_id=1, id="other", user_id=2, title="Other", status="READY_FOR_REVIEW",
                                     updated_at=event_time)])
            db.commit()
        [item] = self.read(params=OCTOBER)["recentAiActivity"]["items"]
        self.assertEqual(item["threadId"], "owned")
        self.assertEqual(item["eventType"], "THREAD_UPDATED")
        self.assertEqual(datetime.fromisoformat(item["occurredAt"]), event_time.replace(tzinfo=UTC))
        self.assertNotIn("Fixture private text", item["title"])
        with patch.object(self.actor, "id", 2), patch.object(self.actor, "role", UserRole.ADMIN):
            self.assertEqual(self.response().status_code, 422)
            self.assertEqual(self.read(params={"branchId": "1"})["recentAiActivity"]["items"], [])
        with Session(self.engine) as db:
            db.get(User, 1).password_hash = hash_password("Dashboard-fixture-1")
            db.commit()
        login = self.client.post("/api/v1/auth/login", headers=BROWSER_HEADERS,
                                 json={"email": "dashboard@example.com", "password": "Dashboard-fixture-1"})
        self.assertEqual(login.status_code, 200, login.text)
        self.assertEqual(self.client.get(DASHBOARD).json()["recentAiActivity"]["items"][0]["threadId"], "owned")
        endpoint = self.client.get("/openapi.json").json()["paths"][DASHBOARD]["get"]
        self.assertEqual({item["name"] for item in endpoint["parameters"]},
                         {"period", "branchId", "categoryId", "transactionLimit"})

    def test_mysql_snapshot_and_large_decimal(self):
        if self.engine.dialect.name != "mysql":
            self.skipTest("Requires isolated MySQL to verify concurrent snapshots and DECIMAL(19,2).")
        original = reports.get_profit_loss
        amount = "99999999999999999.99"
        self.journal("2026-10-04", [("1101", amount, "0"), ("4101", "0", amount)])

        def post_during_read(db, query, branch):
            result = original(db, query, branch)
            self.journal("2026-10-05", [("1102", "0.01", "0"), ("4101", "0", "0.01")])
            return result

        with patch.object(reports, "get_profit_loss", side_effect=post_during_read):
            snapshot = self.read(params=OCTOBER)
        self.assertEqual(snapshot["kpis"]["cashBalance"]["value"], amount)
        self.assertEqual(snapshot["kpis"]["totalRevenue"]["value"], amount)
        self.assertEqual(snapshot["metadata"]["transactionMatchCount"], 1)
        after = self.read(params=OCTOBER)
        self.assertEqual(after["kpis"]["cashBalance"]["value"], "100000000000000000.00")
        self.assertEqual(after["kpis"]["totalRevenue"]["value"], "100000000000000000.00")
