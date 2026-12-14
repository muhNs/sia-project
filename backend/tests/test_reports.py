from datetime import date
from decimal import Decimal
from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateIndex, CreateTable

from app.core.config import get_settings
from app.core.security import hash_password
from app.database.models.account import Account
from app.database.models.auth_session import AuthSession
from app.database.models.enums import AccountStatus, JournalSource, JournalStatus, JournalType, UserRole
from app.database.models.journal import Journal, JournalDetail
from app.database.models.user import User
from app.database.session import get_db
from app.main import app
from app.middleware.authentication import authenticate


PROFIT_LOSS = "/api/v1/reports/profit-loss"
BALANCE_SHEET = "/api/v1/reports/balance-sheet"
NOVEMBER = {"dateFrom": "2026-11-01", "dateTo": "2026-11-30"}
AS_OF = {"asOf": "2026-11-30"}
BROWSER_HEADERS = {"Origin": "http://localhost:5173", "X-Requested-With": "XMLHttpRequest"}


class ReportsApiTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password_hash = hash_password("Report-test-1")

    def setUp(self):
        self.engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        self.addCleanup(self.engine.dispose)
        with self.engine.begin() as connection:
            for model in (User, AuthSession, Account, Journal, JournalDetail):
                ddl = str(CreateTable(model.__table__).compile(dialect=connection.dialect))
                ddl = ddl.replace("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP", "CURRENT_TIMESTAMP")
                if model is AuthSession:
                    ddl = ddl.replace("id BIGINT", "id INTEGER")
                connection.exec_driver_sql(ddl)
                for index in model.__table__.indexes:
                    connection.execute(CreateIndex(index))

        def isolated_db():
            with Session(self.engine, autoflush=False, expire_on_commit=False) as db:
                yield db

        self.enterContext(patch.dict(app.dependency_overrides, {get_db: isolated_db}))
        self.enterContext(patch.object(get_settings(), "business_name", "Perusahaan Contoh"))
        self.client = self.enterContext(TestClient(app, base_url="https://testserver"))
        self.journal_sequence = 0

        with Session(self.engine) as db:
            for role in UserRole:
                db.add(User(nama=role.value, email=f"{role.lower()}@example.com",
                            password_hash=self.password_hash, role=role, status=True))
            for code, name, category, subcategory, normal in (
                ("0012", "Kas", "ASSET", "Aset Lancar", "DEBIT"),
                ("1201", "Persediaan", "ASSET", "aset_lancar", "DEBIT"),
                ("1701", "Peralatan", "ASSET", "Aset Tetap", "DEBIT"),
                ("1799", "Akumulasi Penyusutan", "ASSET", "Aset Tetap", "CREDIT"),
                ("2101", "Utang Usaha", "LIABILITY", "Utang Jangka Pendek", "CREDIT"),
                ("3101", "Modal Pemilik", "EQUITY", "Modal", "CREDIT"),
                ("3201", "Saldo Laba", "EQUITY", "Laba Ditahan", "CREDIT"),
                ("3301", "Prive", "EQUITY", "Prive", "DEBIT"),
                ("4101", "Penjualan", "REVENUE", "PENJUALAN_BERSIH", "CREDIT"),
                ("4102", "Retur Penjualan", "REVENUE", "Retur Penjualan", "DEBIT"),
                ("4201", "Pendapatan Operasional", "REVENUE", "Pendapatan Operasional Lain", "CREDIT"),
                ("4301", "Pendapatan Lain", "REVENUE", "Penghasilan Lain", "CREDIT"),
                ("5101", "HPP", "EXPENSE", "Harga Pokok Penjualan", "DEBIT"),
                ("6101", "Beban Gaji", "EXPENSE", "Beban Operasional", "DEBIT"),
                ("7101", "Bunga", "EXPENSE", "Beban Keuangan", "DEBIT"),
                ("8101", "Pajak", "EXPENSE", "Beban Pajak Penghasilan", "DEBIT"),
                ("9101", "Beban Lain", "EXPENSE", None, "DEBIT"),
                ("9102", "Beban Koreksi", "EXPENSE", "Subkategori bebas", "DEBIT"),
            ):
                db.add(Account(kode_akun=code, nama_akun=name, kategori_akun=category,
                               subkategori_akun=subcategory, saldo_normal=normal, status=AccountStatus.ACTIVE))
            db.commit()

    def login(self, role=UserRole.ACCOUNTANT):
        response = self.client.post(
            "/api/v1/auth/login",
            json={"email": f"{role.lower()}@example.com", "password": "Report-test-1"},
            headers=BROWSER_HEADERS,
        )
        self.assertEqual(response.status_code, 200, response.text)

    def journal(self, day, lines, *, kind=JournalType.GENERAL, status=JournalStatus.POSTED):
        self.journal_sequence += 1
        with Session(self.engine) as db:
            journal = Journal(
                nomor_jurnal=f"REPORT-{self.journal_sequence}", tanggal=date.fromisoformat(day),
                deskripsi="Fixture laporan", jenis_jurnal=kind, status=status,
                sumber=JournalSource.MANUAL, created_by=2,
                details=[
                    JournalDetail(line_no=index, kode_akun=code, debit=Decimal(debit), kredit=Decimal(credit))
                    for index, (code, debit, credit) in enumerate(lines, 1)
                ],
            )
            db.add(journal)
            db.flush()
            journal_id = journal.id
            db.commit()
            return journal_id

    def base_journals(self, sale_status=JournalStatus.POSTED):
        self.journal("2026-10-31", [("1201", "60000", "0"), ("3101", "0", "60000")], kind=JournalType.OPENING)
        return self.journal(
            "2026-11-01",
            [("0012", "100000", "0"), ("4101", "0", "100000"), ("5101", "60000", "0"), ("1201", "0", "60000")],
            status=sale_status,
        )

    def report(self, endpoint, params):
        response = self.client.get(endpoint, params=params)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def assert_totals(self, report, **values):
        self.assertEqual({key: report[key] for key in values}, values)

    def test_base_fixture_and_historical_account_reconcile_with_ledger(self):
        self.login()
        self.base_journals()
        with Session(self.engine) as db:
            account = db.get(Account, "5101")
            account.status = AccountStatus.INACTIVE
            account.nama_akun = "Biaya Produk Terjual"
            db.commit()

        profit_loss = self.report(PROFIT_LOSS, NOVEMBER)
        self.assert_totals(profit_loss, entity="Perusahaan Contoh", currency="IDR", journalCount=1,
                           totalRevenue="100000.00", totalExpenses="60000.00", grossProfit="40000.00",
                           operatingProfit="40000.00", profit="40000.00", **NOVEMBER)
        self.assertEqual(profit_loss["expenses"], [
            {"accountCode": "5101", "accountName": "Biaya Produk Terjual", "reportGroup": "HPP", "amount": "60000.00"}
        ])
        self.assertEqual(profit_loss["subtotals"], [
            {"category": "REVENUE", "reportGroup": "PENJUALAN_BERSIH", "amount": "100000.00"},
            {"category": "EXPENSE", "reportGroup": "HPP", "amount": "60000.00"},
        ])

        balance = self.report(BALANCE_SHEET, AS_OF)
        self.assert_totals(balance, journalCount=2, totalAssets="100000.00", totalLiabilities="0.00",
                           recordedEquity="60000.00", unclosedEarnings="40000.00", totalEquity="100000.00",
                           liabilitiesAndEquity="100000.00", difference="0.00", isBalanced=True, **AS_OF)
        self.assertEqual([(row["accountCode"], row["amount"]) for row in balance["assets"]],
                         [("0012", "100000.00"), ("1201", "0.00")])

        for code, report_amount in (("0012", "100000.00"), ("1201", "0.00"), ("5101", "60000.00")):
            ledger = self.report("/api/v1/ledger", {"accountCode": code, **NOVEMBER})["summary"]
            net = Decimal(ledger["openingBalance"]) + Decimal(ledger["totalDebit"]) - Decimal(ledger["totalCredit"])
            self.assertEqual(net, Decimal(report_amount))

    def test_draft_is_excluded_until_posted_and_opening_boundary_is_inclusive(self):
        self.login()
        sale_id = self.base_journals(sale_status=JournalStatus.DRAFT)
        report = self.report(PROFIT_LOSS, NOVEMBER)
        self.assert_totals(report, journalCount=0, revenue=[], expenses=[], subtotals=[], totalRevenue="0.00",
                           totalExpenses="0.00", grossProfit=None, operatingProfit=None, profit="0.00")
        empty = self.report(BALANCE_SHEET, {"asOf": "2026-10-30"})
        self.assert_totals(empty, journalCount=0, assets=[], liabilities=[], equity=[], subtotals=[],
                           totalAssets="0.00", totalLiabilities="0.00", recordedEquity="0.00", totalEquity="0.00",
                           liabilitiesAndEquity="0.00", unclosedEarnings="0.00", difference="0.00", isBalanced=True)
        for position in ("2026-10-31", "2026-11-30"):
            self.assert_totals(self.report(BALANCE_SHEET, {"asOf": position}), journalCount=1,
                               totalAssets="60000.00", totalEquity="60000.00", unclosedEarnings="0.00")
        posted = self.client.post(f"/api/v1/journals/{sale_id}/post", headers=BROWSER_HEADERS)
        self.assertEqual(posted.status_code, 200, posted.text)
        self.assert_totals(self.report(PROFIT_LOSS, NOVEMBER), journalCount=1, profit="40000.00")
        self.assert_totals(self.report(BALANCE_SHEET, AS_OF), journalCount=2, unclosedEarnings="40000.00")

    def test_loss_date_bounds_and_cents(self):
        self.login()
        self.base_journals()
        self.journal("2026-11-30", [("6101", "55000", "0"), ("0012", "0", "55000")])
        self.journal("2026-12-01", [("0012", "0.01", "0"), ("4101", "0", "0.01")])
        self.assert_totals(self.report(PROFIT_LOSS, NOVEMBER), journalCount=2, grossProfit="40000.00",
                           operatingProfit="-15000.00", profit="-15000.00")
        self.assert_totals(self.report(BALANCE_SHEET, AS_OF), journalCount=3, unclosedEarnings="-15000.00",
                           totalAssets="45000.00", totalEquity="45000.00", difference="0.00")
        self.assert_totals(self.report(PROFIT_LOSS, {"dateFrom": "2026-12-01", "dateTo": "2026-12-01"}),
                           profit="0.01", journalCount=1)

    def test_contra_accounts_and_nonoperating_amounts(self):
        self.login()
        self.base_journals()
        self.journal("2026-11-15", [("4102", "10000", "0"), ("0012", "0", "10000")])
        self.journal("2026-11-16", [("1701", "20000", "0"), ("2101", "0", "20000")])
        self.journal("2026-11-17", [("6101", "2000", "0"), ("1799", "0", "2000")])
        self.journal("2026-11-18", [("0012", "7000", "0"), ("4201", "0", "3000"), ("4301", "0", "4000")])
        self.journal("2026-11-19", [("7101", "1000", "0"), ("8101", "500", "0"), ("0012", "0", "1500")])
        self.journal("2026-11-20", [("3301", "1000", "0"), ("0012", "0", "1000")])

        report = self.report(PROFIT_LOSS, NOVEMBER)
        self.assert_totals(report, journalCount=5, totalRevenue="97000.00", totalExpenses="63500.00",
                           grossProfit="30000.00", operatingProfit="31000.00", profit="33500.00")
        self.assertEqual([(row["accountCode"], row["amount"]) for row in report["revenue"]],
                         [("4101", "100000.00"), ("4102", "-10000.00"), ("4201", "3000.00"), ("4301", "4000.00")])
        balance = self.report(BALANCE_SHEET, AS_OF)
        self.assert_totals(balance, journalCount=8, totalAssets="112500.00", totalLiabilities="20000.00",
                           recordedEquity="59000.00", totalEquity="92500.00", difference="0.00")
        self.assertEqual(balance["assets"][-1]["amount"], "-2000.00")
        self.assertEqual(balance["equity"][-1]["amount"], "-1000.00")

    def test_unmapped_nonzero_accounts_suppress_subtotals_even_when_they_net_to_zero(self):
        self.login()
        self.base_journals()
        self.journal("2026-11-20", [("9101", "1000", "0"), ("0012", "0", "1000")])
        report = self.report(PROFIT_LOSS, NOVEMBER)
        self.assert_totals(report, totalExpenses="61000.00", profit="39000.00", grossProfit=None, operatingProfit=None)
        self.journal("2026-11-21", [("0012", "1000", "0"), ("9102", "0", "1000")])
        report = self.report(PROFIT_LOSS, NOVEMBER)
        self.assertEqual(report["subtotals"][-1],
                         {"category": "EXPENSE", "reportGroup": "BELUM_DIPETAKAN", "amount": "0.00"})
        self.assert_totals(report, profit="40000.00", grossProfit=None, operatingProfit=None)

    def test_subtotals_need_sales_or_hpp_activity(self):
        self.login()
        self.journal("2026-11-20", [("0012", "500", "0"), ("4301", "0", "500")])
        self.assert_totals(self.report(PROFIT_LOSS, NOVEMBER), profit="500.00", grossProfit=None, operatingProfit=None)
        self.journal("2026-11-21", [("0012", "100", "0"), ("4101", "0", "100")])
        self.journal("2026-11-22", [("4101", "100", "0"), ("0012", "0", "100")])
        self.assert_totals(self.report(PROFIT_LOSS, NOVEMBER), profit="500.00", grossProfit="0.00", operatingProfit="0.00")

    def test_general_transfer_to_retained_earnings_keeps_total_equity(self):
        self.login()
        self.base_journals()
        self.journal("2026-12-01", [("4101", "100000", "0"), ("5101", "0", "60000"), ("3201", "0", "40000")])
        self.assert_totals(self.report(PROFIT_LOSS, NOVEMBER), profit="40000.00")
        self.assert_totals(self.report(BALANCE_SHEET, AS_OF), recordedEquity="60000.00", unclosedEarnings="40000.00")
        report = self.report(BALANCE_SHEET, {"asOf": "2026-12-01"})
        self.assert_totals(report, recordedEquity="100000.00", unclosedEarnings="0.00", totalEquity="100000.00")
        self.assertEqual(report["equity"][-1]["reportGroup"], "SALDO_LABA")

    def test_invalid_account_references_fail_without_partial_totals(self):
        self.login()
        self.base_journals()
        with self.engine.begin() as connection:
            connection.exec_driver_sql("UPDATE accounts SET kategori_akun = 'UNKNOWN' WHERE kode_akun = '4101'")
        for path, params in ((PROFIT_LOSS, NOVEMBER), (BALANCE_SHEET, AS_OF)):
            response = self.client.get(path, params=params)
            self.assertEqual(response.status_code, 409, response.text)
            self.assertIn("Kategori utama akun 4101", response.json()["detail"])

        with self.engine.begin() as connection:
            connection.exec_driver_sql("DELETE FROM accounts WHERE kode_akun = '4101'")
        for path, params in ((PROFIT_LOSS, NOVEMBER), (BALANCE_SHEET, AS_OF)):
            response = self.client.get(path, params=params)
            self.assertEqual(response.status_code, 409, response.text)
            self.assertIn("Akun 4101", response.json()["detail"])

    def test_balance_sheet_returns_difference_for_unbalanced_legacy_data(self):
        self.login()
        self.journal("2026-11-01", [("0012", "0.01", "0")])
        self.assert_totals(self.report(BALANCE_SHEET, AS_OF), difference="0.01", isBalanced=False)
        self.assert_totals(self.report(PROFIT_LOSS, NOVEMBER), profit="0.00", journalCount=0)

    def test_access_validation_and_openapi(self):
        for path, params in ((PROFIT_LOSS, NOVEMBER), (BALANCE_SHEET, AS_OF)):
            self.assertEqual(self.client.get(path, params=params).status_code, 401)
        with patch.dict(app.dependency_overrides, {authenticate: lambda: SimpleNamespace(
            role=SimpleNamespace(value="VIEWER")
        )}):
            self.assertEqual(self.client.get(BALANCE_SHEET, params=AS_OF).status_code, 403)
        self.login(UserRole.ADMIN)
        self.assert_totals(self.report(BALANCE_SHEET, AS_OF), isBalanced=True)
        self.assert_totals(self.report(PROFIT_LOSS, NOVEMBER), journalCount=0)

        for path, params in (
            (PROFIT_LOSS, {"dateFrom": "2026-11-30", "dateTo": "2026-11-01"}),
            (PROFIT_LOSS, {"dateFrom": "2026-11-01"}),
            (PROFIT_LOSS, {"dateFrom": "2026-02-30", "dateTo": "2026-11-01"}),
            (BALANCE_SHEET, {"asOf": "2026-11-01T00:00:00"}),
            (BALANCE_SHEET, {"asOf": "2026-1-01"}),
            (BALANCE_SHEET, {"asOf": "0"}),
            (BALANCE_SHEET, {}),
        ):
            with self.subTest(path=path, params=params):
                response = self.client.get(path, params=params)
                self.assertEqual(response.status_code, 422, response.text)

        spec = self.client.get("/openapi.json").json()
        for path, params, schema in (
            (PROFIT_LOSS, list(NOVEMBER), "ProfitLossResponse"),
            (BALANCE_SHEET, list(AS_OF), "BalanceSheetResponse"),
        ):
            route = spec["paths"][path]["get"]
            self.assertEqual([item["name"] for item in route["parameters"]], params)
            self.assertTrue(all(item["required"] for item in route["parameters"]))
            self.assertEqual(route["responses"]["200"]["content"]["application/json"]["schema"]["$ref"],
                             f"#/components/schemas/{schema}")
        self.assertEqual(spec["components"]["schemas"]["ReportAccount"]["properties"]["amount"]["type"], "string")
