import io
import unittest
from datetime import date

from openpyxl import Workbook
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.database import model_registry  # noqa: F401 - register ORM relationships
from app.database.models.account import Account
from app.database.models.enums import AccountCategory, AccountStatus, NormalBalance
from app.services.coa.importer import AccountImportError, import_accounts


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
        with cls.engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE TABLE accounts (kode_akun VARCHAR(20) PRIMARY KEY, nama_akun VARCHAR(100) NOT NULL, kategori_akun VARCHAR(20) NOT NULL, subkategori_akun VARCHAR(100), saldo_normal VARCHAR(10) NOT NULL, status VARCHAR(10) NOT NULL, created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL)"
            )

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
        rows = [[" TYPE ", " KODE ", " AKUN "]]
        for index in range(80):
            code = 1000 + index
            name = "Prive Pemilik" if index == 42 else f"Akun {index}"
            rows.append([categories[index % 5], code, name])
        content = excel(rows)
        with Session(self.engine, autoflush=False) as db:
            first = import_accounts(db, "CoA.xlsx", content)
            second = import_accounts(db, "CoA.xlsx", content)
            prive = db.get(Account, "1042")
            ordinary_equity = db.get(Account, "1002")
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
                    account = db.get(Account, str(1000 + index))
                    self.assertEqual((account.kategori_akun, account.saldo_normal), (category, balance))
        self.assertEqual(prive.kategori_akun, AccountCategory.EQUITY)
        self.assertEqual(prive.saldo_normal, NormalBalance.DEBIT)
        self.assertEqual(ordinary_equity.saldo_normal, NormalBalance.CREDIT)

    def test_csv_bom_reordered_header_quoted_text_and_leading_zero(self):
        content = '\ufeff Nama Akun ; Tipe Akun ; Kode Akun\r\n"Kas, ""utama""";Aset;0011\r\n'.encode()
        with Session(self.engine, autoflush=False) as db:
            result = import_accounts(db, "sample.csv", content)
            account = db.get(Account, "0011")
        self.assertEqual(result.created, 1)
        self.assertEqual(account.nama_akun, 'Kas, "utama"')
        self.assertEqual(account.status, AccountStatus.ACTIVE)

    def test_excel_text_code_and_category_aliases(self):
        content = excel([
            ["Kategori Akun", "Kode Akun", "Nama Akun"],
            ["Pendapatan", "0011", "Pendapatan Jasa"],
            ["Beban", "0012", "Beban Gaji"],
            ["Biaya", "0013", "Biaya Bank"],
        ])
        with Session(self.engine, autoflush=False) as db:
            result = import_accounts(db, "aliases.xlsx", content)
            accounts = [db.get(Account, code) for code in ("0011", "0012", "0013")]
        self.assertEqual(result.created, 3)
        self.assertEqual([account.kode_akun for account in accounts], ["0011", "0012", "0013"])
        self.assertEqual([account.kategori_akun for account in accounts], [AccountCategory.REVENUE, AccountCategory.EXPENSE, AccountCategory.EXPENSE])

    def test_physical_row_after_quoted_newline_and_atomic_validation(self):
        content = b'TYPE,KODE,AKUN\nAset,0011,"Kas\nUtama"\nUnknown,0012,Salah\n'
        with Session(self.engine, autoflush=False) as db:
            with self.assertRaises(AccountImportError) as caught:
                import_accounts(db, "sample.csv", content)
        self.assertEqual(caught.exception.status_code, 422)
        self.assertEqual(caught.exception.errors[0]["row"], 4)
        self.assertEqual(caught.exception.errors[0]["field"], "TYPE")
        self.assertEqual(self.count(), 0)

    def test_duplicate_and_stored_conflict_roll_back_whole_batch(self):
        with Session(self.engine, autoflush=False) as db:
            import_accounts(db, "old.csv", b"TYPE,KODE,AKUN\nAset,1001,Kas\n")
            with self.assertRaises(AccountImportError) as duplicate:
                import_accounts(db, "duplicate.csv", b"TYPE,KODE,AKUN\nAset,1002,Bank\nAset,1002,Bank\n")
            self.assertEqual(duplicate.exception.status_code, 422)
            self.assertEqual(duplicate.exception.errors[0]["row"], 3)
            with self.assertRaises(AccountImportError) as normalized_duplicate:
                import_accounts(db, "case.csv", b"TYPE,KODE,AKUN\nAset,AbC,Kas\nAset,abc,Kas\n")
            self.assertEqual(normalized_duplicate.exception.status_code, 422)
            with self.assertRaises(AccountImportError) as conflict:
                import_accounts(db, "conflict.csv", b"TYPE,KODE,AKUN\nAset,1003,Piutang\nAset,1001,Nama baru\n")
            self.assertEqual(conflict.exception.status_code, 409)
            self.assertEqual(conflict.exception.errors[0]["row"], 3)
        self.assertEqual(self.count(), 1)

    def test_invalid_headers_missing_columns_fractional_code_and_empty_file(self):
        cases = [
            ("missing.csv", b"TYPE,KODE\nAset,1001\n", "AKUN"),
            ("duplicate.csv", b"TYPE,KODE,AKUN,Nama Akun\nAset,1001,Kas,Kas\n", "AKUN"),
            ("incomplete.csv", b"TYPE,KODE,AKUN\nAset,1001\n", "AKUN"),
            ("fraction.xlsx", excel([["TYPE", "KODE", "AKUN"], ["Aset", 1101.5, "Kas"]]), "KODE"),
            ("date.xlsx", excel([["TYPE", "KODE", "AKUN"], ["Aset", date(2026, 1, 1), "Kas"]]), "KODE"),
            ("empty.csv", b"TYPE,KODE,AKUN\n", "file"),
            ("bad.csv", b"TYPE,KODE,AKUN\nAset,1001,Kas\nLiabilitas,1002,Utang\n\xff", "file"),
            ("malformed.csv", b'TYPE,KODE,AKUN\nAset,1001,"Kas belum selesai\n', "file"),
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
            import_accounts(db, "old.csv", b"TYPE,KODE,AKUN\nEkuitas,3102,Prive\n")
            account = db.get(Account, "3102")
            account.status = AccountStatus.INACTIVE
            db.commit()
            result = import_accounts(db, "old.csv", b"TYPE,KODE,AKUN\nEkuitas,3102,Prive\n")
            db.refresh(account)
        self.assertEqual((result.created, result.skipped), (0, 1))
        self.assertEqual(account.status, AccountStatus.INACTIVE)
        self.assertEqual(account.saldo_normal, NormalBalance.DEBIT)


if __name__ == "__main__":
    unittest.main()
