from datetime import date
from decimal import Decimal
import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database.models.account import Account
from app.database.models.enums import (
    AccountCategory,
    AccountStatus,
    JournalNumberMode,
    JournalSource,
    JournalStatus,
    JournalType,
    NormalBalance,
)
from app.database.models.journal import Journal, JournalDetail
from app.database.models.user import User  # noqa: F401 - registers Journal.creator
from app.database.models.auth_session import AuthSession  # noqa: F401 - registers User.auth_sessions
from app.services.ledger.schemas import LedgerQuery
from app.services.ledger.service import get_ledger


class LedgerServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite+pysqlite:///:memory:")
        with cls.engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE TABLE accounts (kode_akun VARCHAR(20) PRIMARY KEY, nama_akun VARCHAR(100) NOT NULL, kategori_akun VARCHAR(20) NOT NULL, subkategori_akun VARCHAR(100), saldo_normal VARCHAR(10) NOT NULL, status VARCHAR(10) NOT NULL, created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL)"
            )
            connection.exec_driver_sql(
                "CREATE TABLE journals (id INTEGER PRIMARY KEY AUTOINCREMENT, nomor_jurnal VARCHAR(30) UNIQUE NOT NULL, tanggal DATE NOT NULL, deskripsi TEXT NOT NULL, jenis_jurnal VARCHAR(20) NOT NULL, status VARCHAR(20) NOT NULL, sumber VARCHAR(20) NOT NULL, numbering_mode VARCHAR(20) NOT NULL, opening_marker INTEGER, created_by INTEGER NOT NULL, created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL)"
            )
            connection.exec_driver_sql(
                "CREATE TABLE journal_details (id INTEGER PRIMARY KEY AUTOINCREMENT, journal_id INTEGER NOT NULL, line_no INTEGER NOT NULL, kode_akun VARCHAR(20) NOT NULL, debit DECIMAL(19,2) NOT NULL, kredit DECIMAL(19,2) NOT NULL)"
            )

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def setUp(self):
        with self.engine.begin() as connection:
            connection.exec_driver_sql("DELETE FROM journal_details")
            connection.exec_driver_sql("DELETE FROM journals")
            connection.exec_driver_sql("DELETE FROM accounts")
        with Session(self.engine) as db:
            db.add(
                Account(
                    kode_akun="0012",
                    nama_akun="Kas",
                    kategori_akun=AccountCategory.ASSET,
                    saldo_normal=NormalBalance.DEBIT,
                    status=AccountStatus.ACTIVE,
                )
            )
            db.commit()

    def test_opening_is_not_repeated_and_page_two_has_correct_running_balance(self):
        with Session(self.engine) as db:
            journals = [
                Journal(nomor_jurnal="OPEN", tanggal=date(2026, 10, 31), deskripsi="Saldo", jenis_jurnal=JournalType.OPENING, status=JournalStatus.POSTED, sumber=JournalSource.MANUAL, numbering_mode=JournalNumberMode.MANUAL, created_by=1),
                Journal(nomor_jurnal="SALE", tanggal=date(2026, 11, 1), deskripsi="Penjualan", jenis_jurnal=JournalType.GENERAL, status=JournalStatus.POSTED, sumber=JournalSource.MANUAL, numbering_mode=JournalNumberMode.MANUAL, created_by=1),
                Journal(nomor_jurnal="PAY", tanggal=date(2026, 11, 2), deskripsi="Beban", jenis_jurnal=JournalType.GENERAL, status=JournalStatus.POSTED, sumber=JournalSource.MANUAL, numbering_mode=JournalNumberMode.MANUAL, created_by=1),
            ]
            db.add_all(journals)
            db.flush()
            db.add_all([
                JournalDetail(journal_id=journals[0].id, line_no=1, kode_akun="0012", debit=Decimal("1000.00"), kredit=Decimal("0.00")),
                JournalDetail(journal_id=journals[1].id, line_no=1, kode_akun="0012", debit=Decimal("200.00"), kredit=Decimal("0.00")),
                JournalDetail(journal_id=journals[2].id, line_no=1, kode_akun="0012", debit=Decimal("0.00"), kredit=Decimal("50.00")),
            ])
            db.commit()
            result = get_ledger(db, LedgerQuery(account_code="0012", date_from=date(2026, 11, 1), date_to=date(2026, 11, 2), page=2, page_size=1))

        self.assertEqual(result.summary.opening_balance, "1000.00")
        self.assertEqual(result.summary.closing_balance, "1150.00")
        self.assertEqual(result.pagination.total_items, 2)
        self.assertEqual(result.entries[0].journal_code, "PAY")
        self.assertEqual(result.entries[0].running_balance, "1150.00")

    def test_export_all_ignores_page_and_preserves_balances_and_filters(self):
        with Session(self.engine) as db:
            journals = [
                Journal(nomor_jurnal="OPEN", tanggal=date(2026, 11, 1), deskripsi="Saldo awal", jenis_jurnal=JournalType.OPENING, status=JournalStatus.POSTED, sumber=JournalSource.MANUAL, numbering_mode=JournalNumberMode.MANUAL, created_by=1),
                *[
                    Journal(nomor_jurnal=f"IN-{index:03}", tanggal=date(2026, 11, 1), deskripsi="Mutasi", jenis_jurnal=JournalType.GENERAL, status=JournalStatus.POSTED, sumber=JournalSource.MANUAL, numbering_mode=JournalNumberMode.MANUAL, created_by=1)
                    for index in range(105)
                ],
                Journal(nomor_jurnal="OUT", tanggal=date(2026, 11, 2), deskripsi="Keluar", jenis_jurnal=JournalType.GENERAL, status=JournalStatus.POSTED, sumber=JournalSource.MANUAL, numbering_mode=JournalNumberMode.MANUAL, created_by=1),
                Journal(nomor_jurnal="DRAFT", tanggal=date(2026, 11, 2), deskripsi="Draf", jenis_jurnal=JournalType.GENERAL, status=JournalStatus.DRAFT, sumber=JournalSource.MANUAL, numbering_mode=JournalNumberMode.MANUAL, created_by=1),
                Journal(nomor_jurnal="LATER", tanggal=date(2026, 11, 3), deskripsi="Luar periode", jenis_jurnal=JournalType.GENERAL, status=JournalStatus.POSTED, sumber=JournalSource.MANUAL, numbering_mode=JournalNumberMode.MANUAL, created_by=1),
            ]
            db.add_all(journals)
            db.flush()
            db.add_all([
                JournalDetail(journal_id=journal.id, line_no=1, kode_akun="0012", debit=debit, kredit=credit)
                for journal, debit, credit in [
                    (journals[0], Decimal("10.00"), Decimal("0.00")),
                    *[(journal, Decimal("1.00"), Decimal("0.00")) for journal in journals[1:106]],
                    (journals[106], Decimal("0.00"), Decimal("120.00")),
                    (journals[107], Decimal("500.00"), Decimal("0.00")),
                    (journals[108], Decimal("20.00"), Decimal("0.00")),
                ]
            ])
            db.commit()
            query = LedgerQuery(account_code="0012", date_from=date(2026, 11, 1), date_to=date(2026, 11, 2), page=2, page_size=10)
            page = get_ledger(db, query)
            export = get_ledger(db, query, export_all=True)
            empty = get_ledger(db, LedgerQuery(account_code="0012", date_from=date(2026, 10, 1), date_to=date(2026, 10, 2)), export_all=True)

        self.assertEqual(len(page.entries), 10)
        self.assertEqual(len(export.entries), 106)
        self.assertEqual(export.summary, page.summary)
        self.assertEqual(export.summary.opening_balance, "10.00")
        self.assertEqual(export.summary.closing_balance, "-5.00")
        self.assertEqual(export.entries[0].running_balance, "11.00")
        self.assertEqual(export.entries[-1].journal_code, "OUT")
        self.assertEqual(export.entries[-1].running_balance_side, NormalBalance.CREDIT)
        self.assertEqual([entry.journal_code for entry in page.entries], [entry.journal_code for entry in export.entries[10:20]])
        self.assertEqual(empty.entries, [])
        self.assertEqual(empty.summary.closing_balance, "0.00")


if __name__ == "__main__":
    unittest.main()
