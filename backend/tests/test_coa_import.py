import io
import unittest
from datetime import date

from openpyxl import Workbook
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from tests.branch_fixtures import account_by_code, create_sqlite_schema
from app.database.models.user import User
from app.database.models.enums import UserRole

from app.database import model_registry  # noqa: F401 - register ORM relationships
from app.database.models.account import Account
from app.database.models.enums import AccountCategory, AccountStatus, NormalBalance
from app.services.coa.importer import AccountImportError, import_accounts as import_scoped_accounts


def import_accounts(db, filename, content):
    return import_scoped_accounts(db, filename, content, db.get(User, 1))


def excel(rows):
    workbook = Workbook()
    sheet = workbook.active
    for row in rows:
        sheet.append(row)
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


class CoaImportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite+pysqlite:///:memory:")
        create_sqlite_schema(cls.engine)
        with Session(cls.engine) as db:
            db.add(User(id=1, nama="Uploader", email="uploader@example.com", password_hash="fixture",
                        role=UserRole.ACCOUNTANT, status=True, branch_id=1))
            db.commit()

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def setUp(self):
        with self.engine.begin() as connection:
            connection.exec_driver_sql("DELETE FROM accounts")

    def count(self):
        with Session(self.engine) as db:
            return db.scalar(select(func.count()).select_from(Account))

    def test_excel_80_accounts_and_idempotent_upload(self):
        categories = ["Aset", "Liabilitas", "Ekuitas", "Income", "Cost"]
        groups = ["Aset Lancar", "Liabilitas Jangka Pendek", "Ekuitas Lain", "Penjualan", "HPP / COGS"]
        rows = [[" TYPE ", " KODE ", " AKUN ", "Grup Laporan"]]
        for index in range(80):
            code = 1000 + index
            name = "Prive Pemilik" if index == 42 else f"Akun {index}"
            rows.append([categories[index % 5], code, name, groups[index % 5]])
        content = excel(rows)
        with Session(self.engine, autoflush=False) as db:
            first = import_accounts(db, "CoA.xlsx", content)
            second = import_accounts(db, "CoA.xlsx", content)
            prive = account_by_code(db, "1042")
            ordinary_equity = account_by_code(db, "1002")
        self.assertEqual((first.created, first.skipped), (80, 0))
        self.assertEqual((second.created, second.skipped), (0, 80))
        self.assertEqual(self.count(), 80)
        with Session(self.engine) as db:
            for index, category, balance in [
                (0, AccountCategory.ASSET, NormalBalance.DEBIT),
                (1, AccountCategory.LIABILITY, NormalBalance.CREDIT),
                (2, AccountCategory.EQUITY, NormalBalance.CREDIT),
                (3, AccountCategory.REVENUE, NormalBalance.CREDIT),
                (4, AccountCategory.EXPENSE, NormalBalance.DEBIT),
            ]:
                with self.subTest(category=category):
                    account = account_by_code(db, str(1000 + index))
                    self.assertEqual((account.kategori_akun, account.saldo_normal), (category, balance))
                    if category == AccountCategory.REVENUE:
                        self.assertEqual(account.report_group, "PENJUALAN")
        self.assertEqual(prive.kategori_akun, AccountCategory.EQUITY)
        self.assertEqual(prive.saldo_normal, NormalBalance.DEBIT)
        self.assertEqual(ordinary_equity.saldo_normal, NormalBalance.CREDIT)

    def test_csv_bom_reordered_header_quoted_text_and_leading_zero(self):
        content = '\ufeff Nama Akun ; Tipe Akun ; Kode Akun;Report Group;SUBKATEGORI\r\n"Kas, ""utama""";Aset;0011;ASET_LANCAR;Kas harian\r\n'.encode()
        with Session(self.engine, autoflush=False) as db:
            result = import_accounts(db, "sample.csv", content)
            account = account_by_code(db, "0011")
        self.assertEqual(result.created, 1)
        self.assertEqual(account.nama_akun, 'Kas, "utama"')
        self.assertEqual(account.status, AccountStatus.ACTIVE)
        self.assertEqual((account.report_group, account.subkategori_akun), ("ASET_LANCAR", "Kas harian"))

    def test_excel_text_code_and_category_aliases(self):
        content = excel([
            ["Kategori Akun", "Kode Akun", "Nama Akun", "REPORT_GROUP"],
            ["Pendapatan", "0011", "Pendapatan Jasa", "Penghasilan Operasional Lain"],
            ["Beban", "0012", "Beban Gaji", "Beban Operasional"],
            ["Biaya", "0013", "Biaya Bank", "Beban Keuangan"],
        ])
        with Session(self.engine, autoflush=False) as db:
            result = import_accounts(db, "aliases.xlsx", content)
            accounts = [account_by_code(db, code) for code in ("0011", "0012", "0013")]
        self.assertEqual(result.created, 3)
        self.assertEqual([account.kode_akun for account in accounts], ["0011", "0012", "0013"])
        self.assertEqual([account.kategori_akun for account in accounts], [AccountCategory.REVENUE, AccountCategory.EXPENSE, AccountCategory.EXPENSE])

    def test_csv_accepts_sales_code(self):
        content = b"TYPE,KODE,AKUN,REPORT_GROUP\nPendapatan,4101,Penjualan,PENJUALAN\n"
        with Session(self.engine, autoflush=False) as db:
            result = import_accounts(db, "penjualan.csv", content)
            account = account_by_code(db, "4101")
            self.assertEqual((account.kategori_akun, account.report_group), (AccountCategory.REVENUE, "PENJUALAN"))
        self.assertEqual((result.created, result.skipped), (1, 0))

    def test_physical_row_after_quoted_newline_and_atomic_validation(self):
        content = b'TYPE,KODE,AKUN,REPORT_GROUP\nAset,0011,"Kas\nUtama",ASET_LANCAR\nUnknown,0012,Salah,ASET_LANCAR\n'
        with Session(self.engine, autoflush=False) as db:
            with self.assertRaises(AccountImportError) as caught:
                import_accounts(db, "sample.csv", content)
        self.assertEqual(caught.exception.status_code, 422)
        self.assertEqual(caught.exception.errors[0]["row"], 4)
        self.assertEqual(caught.exception.errors[0]["field"], "TYPE")
        self.assertEqual(self.count(), 0)

    def test_duplicate_and_stored_conflict_roll_back_whole_batch(self):
        with Session(self.engine, autoflush=False) as db:
            import_accounts(db, "old.csv", b"TYPE,KODE,AKUN,REPORT_GROUP\nAset,1001,Kas,ASET_LANCAR\n")
            with self.assertRaises(AccountImportError) as duplicate:
                import_accounts(db, "duplicate.csv", b"TYPE,KODE,AKUN,REPORT_GROUP\nAset,1002,Bank,ASET_LANCAR\nAset,1002,Bank,ASET_LANCAR\n")
            self.assertEqual(duplicate.exception.status_code, 422)
            self.assertEqual(duplicate.exception.errors[0]["row"], 3)
            with self.assertRaises(AccountImportError) as normalized_duplicate:
                import_accounts(db, "case.csv", b"TYPE,KODE,AKUN,REPORT_GROUP\nAset,AbC,Kas,ASET_LANCAR\nAset,abc,Kas,ASET_LANCAR\n")
            self.assertEqual(normalized_duplicate.exception.status_code, 422)
            with self.assertRaises(AccountImportError) as conflict:
                import_accounts(db, "conflict.csv", b"TYPE,KODE,AKUN,REPORT_GROUP\nAset,1003,Piutang,ASET_LANCAR\nAset,1001,Kas,ASET_TIDAK_LANCAR\n")
            self.assertEqual(conflict.exception.status_code, 409)
            self.assertEqual(conflict.exception.errors[0]["row"], 3)
        self.assertEqual(self.count(), 1)

    def test_invalid_headers_missing_columns_fractional_code_and_empty_file(self):
        cases = [
            ("legacy.csv", b"TYPE,KODE,AKUN\nAset,1001,Kas\n", "REPORT_GROUP"),
            ("empty-group.csv", b"TYPE,KODE,AKUN,REPORT_GROUP\nAset,1001,Kas,\n", "REPORT_GROUP"),
            ("invalid-group.csv", b"TYPE,KODE,AKUN,REPORT_GROUP\nAset,1001,Kas,PENJUALAN\n", "REPORT_GROUP"),
            ("sentinel.csv", b"TYPE,KODE,AKUN,REPORT_GROUP\nAset,1001,Kas,BELUM_DIPETAKAN\n", "REPORT_GROUP"),
            ("missing.csv", b"TYPE,KODE\nAset,1001\n", "AKUN"),
            ("duplicate.csv", b"TYPE,KODE,AKUN,REPORT_GROUP,Nama Akun\nAset,1001,Kas,ASET_LANCAR,Kas\n", "AKUN"),
            ("incomplete.csv", b"TYPE,KODE,AKUN,REPORT_GROUP\nAset,1001\n", "AKUN"),
            ("fraction.xlsx", excel([["TYPE", "KODE", "AKUN", "REPORT_GROUP"], ["Aset", 1101.5, "Kas", "ASET_LANCAR"]]), "KODE"),
            ("date.xlsx", excel([["TYPE", "KODE", "AKUN", "REPORT_GROUP"], ["Aset", date(2026, 1, 1), "Kas", "ASET_LANCAR"]]), "KODE"),
            ("empty.csv", b"TYPE,KODE,AKUN,REPORT_GROUP\n", "file"),
            ("bad.csv", b"TYPE,KODE,AKUN,REPORT_GROUP\nAset,1001,Kas,ASET_LANCAR\nLiabilitas,1002,Utang,LIABILITAS_JANGKA_PENDEK\n\xff", "file"),
            ("malformed.csv", b'TYPE,KODE,AKUN,REPORT_GROUP\nAset,1001,"Kas belum selesai\n', "file"),
        ]
        with Session(self.engine, autoflush=False) as db:
            for filename, content, field in cases:
                with self.subTest(filename=filename):
                    with self.assertRaises(AccountImportError) as caught:
                        import_accounts(db, filename, content)
                    self.assertEqual(caught.exception.status_code, 422)
                    self.assertTrue(any(problem["field"] == field for problem in caught.exception.errors))
        self.assertEqual(self.count(), 0)

    def test_identical_account_keeps_existing_status(self):
        with Session(self.engine, autoflush=False) as db:
            import_accounts(db, "old.csv", b"TYPE,KODE,AKUN,REPORT_GROUP\nEkuitas,3102,Prive,EKUITAS_LAIN\n")
            account = account_by_code(db, "3102")
            account.status = AccountStatus.INACTIVE
            db.commit()
            result = import_accounts(db, "old.csv", b"TYPE,KODE,AKUN,REPORT_GROUP\nEkuitas,3102,Prive,EKUITAS_LAIN\n")
            db.refresh(account)
        self.assertEqual((result.created, result.skipped), (0, 1))
        self.assertEqual(account.status, AccountStatus.INACTIVE)
        self.assertEqual(account.saldo_normal, NormalBalance.DEBIT)


if __name__ == "__main__":
    unittest.main()
