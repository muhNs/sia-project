"""Opt-in service checks against a disposable MySQL database, never app data."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date
from decimal import Decimal
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch
from uuid import uuid4

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import HTTPException
from pydantic import SecretStr
from sqlalchemy import create_engine, event, func, inspect, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.models.account import Account
from app.database.models.branch import Branch
from tests.branch_fixtures import account_by_code
from app.database.models.ai_agent_thread import AIAgentThread
from app.database.models.enums import AccountCategory, AccountStatus, NormalBalance, ReportGroup, UserRole
from app.database.models.journal import Journal, JournalDetail, JournalIdempotency
from app.database.models.user import User
from app.database.seed_admin import seed_admin
from app.services.ai_agent.schemas import ApproveAction, CancelTransactionAction, ClarifyAction, CreateThreadRequest
from app.services.ai_agent.service import AIAgentService, AgentServiceError
from app.services.dashboard.schemas import DashboardQuery
from app.services.dashboard.service import get_dashboard
from app.services.journals.service import post_journal
from app.services.ledger.schemas import LedgerQuery
from app.services.ledger.service import get_ledger
from app.services.reports.schemas import BalanceSheetQuery, ProfitLossQuery
from app.services.reports.service import get_balance_sheet, get_profit_loss
from tests.ai_provider_responses import SDKResponses, make_settings
from tests import ai_provider_responses
from tests.test_ai_agent_revised_flow import _batch


@unittest.skipUnless(os.environ.get("RUN_AI_AGENT_DB_TEST") == "1", "MySQL service tests are opt-in")
class DatabaseServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        settings = get_settings()
        cls.test_name = f"{settings.db_name[:30]}_ai_api_test_{uuid4().hex[:8]}"
        cls.admin_engine = create_engine(settings.database_url.set(database=""), hide_parameters=True)
        quoted_name = cls.admin_engine.dialect.identifier_preparer.quote(cls.test_name)
        with cls.admin_engine.begin() as connection:
            connection.exec_driver_sql(f"CREATE DATABASE {quoted_name} CHARACTER SET utf8mb4")
        cls.engine = create_engine(settings.database_url.set(database=cls.test_name), hide_parameters=True,
                                   connect_args={"init_command": "SET time_zone = '+00:00'"})

        def cleanup():
            cls.engine.dispose()
            with cls.admin_engine.begin() as connection:
                connection.exec_driver_sql(f"DROP DATABASE {quoted_name}")
            cls.admin_engine.dispose()
        cls.addClassCleanup(cleanup)
        with patch("app.database.session.get_engine", return_value=cls.engine):
            command.upgrade(Config("alembic.ini"), "head")
        with Session(cls.engine) as db:
            first = seed_admin(db, name="Admin fixture", email="stage04-admin@example.com", password="Offline passphrase 2026")
            second = seed_admin(db, name="Admin fixture", email="stage04-admin@example.com", password="Offline passphrase 2026")
            assert first.user.id == second.user.id
            cls.admin_id = first.user.id
            branch = Branch(code="AI", name="AI Test")
            other = Branch(code="OTHER", name="Other branch")
            db.add_all([branch, other])
            db.flush()
            cls.branch_id = branch.id
            cls.other_id = other.id
            actor = User(nama="API Test", email="api-test@example.com", password_hash="unused",
                         role=UserRole.ACCOUNTANT, status=True, branch_id=cls.branch_id)
            db.add(actor)
            colleague = User(nama="Colleague", email="colleague-stage04@example.com", password_hash="unused",
                             role=UserRole.ACCOUNTANT, status=True, branch_id=branch.id)
            other_actor = User(nama="Other", email="other-stage04@example.com", password_hash="unused",
                               role=UserRole.ACCOUNTANT, status=True, branch_id=other.id)
            db.add_all([colleague, other_actor])
            db.flush()
            cls.user_id = actor.id
            cls.colleague_id, cls.other_user_id = colleague.id, other_actor.id
            for code, name, category, normal, group in (
                ("1001", "Kas", AccountCategory.ASSET, NormalBalance.DEBIT, ReportGroup.ASET_LANCAR),
                ("1002", "Bank BCA", AccountCategory.ASSET, NormalBalance.DEBIT, ReportGroup.ASET_LANCAR),
                ("1101", "Piutang", AccountCategory.ASSET, NormalBalance.DEBIT, ReportGroup.ASET_LANCAR),
                ("1201", "Persediaan", AccountCategory.ASSET, NormalBalance.DEBIT, ReportGroup.ASET_LANCAR),
                ("2001", "Utang", AccountCategory.LIABILITY, NormalBalance.CREDIT, ReportGroup.LIABILITAS_JANGKA_PENDEK),
                ("3101", "Modal", AccountCategory.EQUITY, NormalBalance.CREDIT, ReportGroup.MODAL),
                ("4001", "Pendapatan Jasa", AccountCategory.REVENUE, NormalBalance.CREDIT, ReportGroup.PENJUALAN_BERSIH),
                ("5001", "HPP", AccountCategory.EXPENSE, NormalBalance.DEBIT, ReportGroup.HPP),
                ("6001", "Beban Listrik", AccountCategory.EXPENSE, NormalBalance.DEBIT, ReportGroup.BEBAN_OPERASIONAL),
            ):
                for scope in (branch, other):
                    db.add(Account(branch_id=scope.id, kode_akun=code,
                                   nama_akun=name if scope is branch else f"{name} marker-cabang-lain",
                                   kategori_akun=category, saldo_normal=normal, report_group=group,
                                   status=AccountStatus.ACTIVE))
            db.commit()

    def setUp(self):
        self.sdk = self.enterContext(SDKResponses())
        self.directory = self.enterContext(TemporaryDirectory())
        self.settings = make_settings(ai_agent_checkpoint_path=Path(self.directory) / "checkpoints.sqlite")
        self.factory = lambda: Session(self.engine, autoflush=False, expire_on_commit=False)
        self.service = AIAgentService(self.factory, self.user_id, self.branch_id, self.settings)

    def count(self, model):
        with self.factory() as db:
            return db.scalar(select(func.count()).select_from(model))

    def test_model_key_survives_and_scoped_downgrade_requires_restore(self):
        self.assertIn("model_key", {column["name"] for column in inspect(self.engine).get_columns("ai_agent_threads")})
        with patch("app.database.session.get_engine", return_value=self.engine):
            config = Config("alembic.ini")
            command.downgrade(config, "d39f5c27aa18")
            try:
                with self.assertRaisesRegex(RuntimeError, "Pulihkan backup"):
                    command.downgrade(config, "e6a4c2f90b13")
            finally:
                command.upgrade(config, "head")
            self.assertIn("model_key", {column["name"] for column in inspect(self.engine).get_columns("ai_agent_threads")})

    def test_concurrent_approval_restart_and_checkpoint_behind_commit(self):
        before = self.count(Journal)
        state = self.service.create(CreateThreadRequest(message="Pendapatan jasa tunai Rp100.000", model_key="gpt"))
        thread_id = state.thread_id
        backup = Path(self.directory) / "before_commit.sqlite"
        with closing(sqlite3.connect(self.settings.ai_agent_checkpoint_path)) as source, closing(sqlite3.connect(backup)) as target:
            source.backup(target)
        barrier = Barrier(2)

        def approve():
            service = AIAgentService(self.factory, self.user_id, self.branch_id, self.settings)
            barrier.wait(timeout=10)
            return service.action(thread_id, ApproveAction(action="approve", proposal_version=1))

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(approve) for _ in range(2)]
            results = [future.result(timeout=30) for future in futures]
        self.assertEqual(results[0].saved_journals, results[1].saved_journals)
        self.assertEqual(self.count(Journal), before + 1)
        self.settings.ai_agent_checkpoint_path = backup
        restarted = AIAgentService(self.factory, self.user_id, self.branch_id, self.settings)
        reopened = restarted.get_thread(thread_id)
        self.assertEqual(reopened.status, "DRAFT_SAVED")
        self.assertFalse(reopened.can_approve)
        replay = restarted.action(thread_id, ApproveAction(action="approve", proposal_version=1))
        self.assertEqual(replay.saved_journals, results[0].saved_journals)
        self.assertEqual(self.count(Journal), before + 1)

    def test_rollback_on_second_insert_and_retry_existing_approval(self):
        before, idempotencies = self.count(Journal), self.count(JournalIdempotency)
        state = self.service.create(CreateThreadRequest(
            message="Pendapatan jasa tunai Rp100.000\nTagihan listrik Rp350.000 dibayar tunai", model_key="gpt"))
        calls = [0]

        def fail_second(mapper, connection, target):
            calls[0] += 1
            if calls[0] == 2:
                raise RuntimeError("Controlled insert failure")

        event.listen(Journal, "before_insert", fail_second)
        try:
            with self.assertRaises(RuntimeError):
                self.service.action(state.thread_id, ApproveAction(action="approve", proposal_version=1))
        finally:
            event.remove(Journal, "before_insert", fail_second)
        self.assertEqual(self.count(Journal), before)
        self.assertEqual(self.count(JournalIdempotency), idempotencies)
        with self.factory() as db:
            self.assertIsNone(db.get(AIAgentThread, state.thread_id).saved_journals)
        self.assertTrue(self.service.get_thread(state.thread_id).can_retry)
        saved = self.service.retry(state.thread_id)
        self.assertEqual(saved.status, "DRAFT_SAVED")
        self.assertEqual(self.count(Journal), before + 2)

    def test_account_inactivated_after_review_marks_correct_transaction(self):
        before = self.count(Journal)
        state = self.service.create(CreateThreadRequest(
            message="Pendapatan jasa tunai Rp100.000\nTagihan listrik Rp350.000 dibayar tunai", model_key="gpt"))
        with self.factory() as db:
            account_by_code(db, "6001", self.branch_id).status = AccountStatus.INACTIVE
            db.commit()
        try:
            result = self.service.action(state.thread_id, ApproveAction(action="approve", proposal_version=1))
            self.assertEqual(result.status, "NEEDS_CORRECTION")
            self.assertEqual(result.transactions[0].status, "VALID")
            self.assertEqual(result.transactions[1].status, "NEEDS_CORRECTION")
            self.assertEqual(result.transactions[1].issues[0].transaction_id, state.transactions[1].transaction_id)
            self.assertFalse(result.can_approve)
            self.assertEqual(self.count(Journal), before)
        finally:
            with self.factory() as db:
                account_by_code(db, "6001", self.branch_id).status = AccountStatus.ACTIVE
                db.commit()

    def test_mysql_lock_blocks_model_change_during_processing(self):
        state = self.service.create(CreateThreadRequest(message="Tagihan listrik Rp350.000", model_key="gpt"))
        with self.service.dependencies.store.exclusive(state.thread_id):
            # A different service/connection represents another API worker.
            competing = AIAgentService(self.factory, self.user_id, self.branch_id, self.settings)
            with self.assertRaises(AgentServiceError) as error:
                competing.update_model(state.thread_id, "grok")
            self.assertEqual(error.exception.status, 409)
        self.service.update_model(state.thread_id, "grok")
        reopened = AIAgentService(self.factory, self.user_id, self.branch_id, self.settings).get_thread(state.thread_id)
        self.assertEqual(reopened.model_key, "grok")
        result = self.service.action(state.thread_id, ClarifyAction(
            action="clarify", proposal_version=0, transaction_id=state.transactions[0].transaction_id, answer="dibayar tunai"))
        self.assertTrue(result.can_approve)
        self.assertEqual(result.transactions[0].llm_origins[-1]["provider"], "xai")

    def test_fresh_mysql_scope_and_draft_then_post_reconciles_reports(self):
        with self.factory() as db:
            head = ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()
            self.assertEqual(db.scalar(text("SELECT version_num FROM alembic_version")), head)
        state = self.service.create(CreateThreadRequest(
            message="Pendapatan jasa tunai Rp1.000.000 tanggal 2026-11-30", model_key="gpt"))
        self.assertTrue(state.can_approve)
        self.assertNotIn("marker-cabang-lain", str(self.sdk.calls))
        for user, branch, code in (
            (self.colleague_id, self.branch_id, 404),
            (self.other_user_id, self.other_id, 404),
            (self.admin_id, self.branch_id, 401),
        ):
            scoped = AIAgentService(self.factory, user, branch, self.settings)
            with self.assertRaises((AgentServiceError, HTTPException)) as denied:
                scoped.action(state.thread_id, ApproveAction(action="approve", proposal_version=1))
            self.assertEqual(getattr(denied.exception, "status_code", getattr(denied.exception, "status", None)), code)
        self.settings.openai_api_key = SecretStr("")
        self.assertEqual(self.service.get_thread(state.thread_id).proposal_version, 1)
        saved = self.service.action(state.thread_id, ApproveAction(action="approve", proposal_version=1))
        journal_id = saved.saved_journals[0].journal_id
        with self.factory() as db:
            journal = db.get(Journal, journal_id)
            branch = db.get(Branch, self.branch_id)
            actor = db.get(User, self.user_id)
            position = "2026-11-30"
            query = ProfitLossQuery(date_from=position, date_to=position)
            self.assertEqual(journal.status.value, "DRAFT")
            self.assertEqual({row.branch_id for row in journal.details}, {self.branch_id})
            self.assertEqual(db.scalar(select(func.count()).select_from(JournalDetail).where(
                JournalDetail.journal_id == journal_id,
            )), 2)
            self.assertEqual(get_profit_loss(db, query, branch).profit, 0)
            post_journal(db, journal_id, actor)
            self.assertEqual(get_profit_loss(db, query, branch).profit, 1_000_000)
            self.assertEqual(get_balance_sheet(db, BalanceSheetQuery(as_of=position), branch).total_assets, 1_000_000)
            self.assertEqual(get_ledger(db, LedgerQuery(account_code="1001", date_from=position, date_to=position), branch)
                             .summary.closing_balance, "1000000.00")
            with patch("app.services.dashboard.service.business_date", return_value=date(2026, 12, 18)):
                self.assertEqual(get_dashboard(db, DashboardQuery(period="2026-11"), branch, actor)
                                 .kpis.net_profit.value, 1_000_000)

    def test_old_checkpoint_cannot_resume_in_a_fresh_database(self):
        old = self.service.create(CreateThreadRequest(
            message="Pendapatan jasa tunai Rp100.000", model_key="gpt"))
        database = f"sia04_isolation_{uuid4().hex}"
        with self.admin_engine.begin() as connection:
            connection.exec_driver_sql(f"CREATE DATABASE {database} CHARACTER SET utf8mb4")
        fresh = create_engine(self.engine.url.set(database=database), hide_parameters=True)
        try:
            with patch("app.database.session.get_engine", return_value=fresh):
                command.upgrade(Config("alembic.ini"), "head")
            with Session(fresh) as db:
                db.add(Branch(id=self.branch_id, code="NEW", name="Fresh database"))
                db.flush()
                db.add(User(id=self.user_id, branch_id=self.branch_id, nama="Fresh",
                            email="fresh@example.com", password_hash="fixture",
                            role=UserRole.ACCOUNTANT, status=True))
                db.commit()
            new_service = AIAgentService(lambda: Session(fresh), self.user_id, self.branch_id, self.settings)
            with self.assertRaises(AgentServiceError) as denied:
                new_service.retry(old.thread_id)
            self.assertEqual(denied.exception.status, 404)
        finally:
            fresh.dispose()
            with self.admin_engine.begin() as connection:
                connection.exec_driver_sql(f"DROP DATABASE {database}")

    def test_stage08_cancellation_reconciles_two_drafts_and_manual_posting(self):
        day = "2027-01-15"
        before = self.count(Journal)
        parser = ai_provider_responses._transaction

        def parsed(text, context):
            if "bahan baku" in text:
                return _batch(text, "5000000", roles=[
                    {"role_id": "main", "purpose": "persediaan", "category": "ASSET"},
                    {"role_id": "funds", "purpose": "kas", "category": "ASSET"},
                ])["transactions"][0] | {"facts": {"transaction_date": day, "amount": "5000000", "payment": "CASH"}}
            return parser(text, context)

        with patch("tests.ai_provider_responses._transaction", side_effect=parsed):
            state = self.service.create(CreateThreadRequest(
                message=f"Pinjaman bank Rp50.000.000 tanggal {day}\n"
                        f"Beli bahan baku tunai Rp5.000.000 tanggal {day}\n"
                        f"Bayar listrik tunai Rp750.000 tanggal {day}", model_key="gpt"))
        self.assertEqual([item.status for item in state.transactions], ["NEEDS_CLARIFICATION", "VALID", "VALID"])
        calls = len(self.sdk.calls)
        self.settings.openai_api_key = SecretStr("")
        cancelled = self.service.action(state.thread_id, ClarifyAction(
            action="clarify", proposal_version=state.proposal_version, answer="Abaikan jurnal pertama."))
        self.assertEqual(len(self.sdk.calls), calls)
        self.assertEqual(self.count(Journal), before)
        self.assertEqual(cancelled.transaction_summary.model_dump(), {
            "total": 3, "active": 2, "cancelled": 1, "valid": 2, "needs_clarification": 0, "needs_correction": 0,
            "total_debit": "5750000.00", "total_credit": "5750000.00", "ready": True,
        })
        approval = ApproveAction(action="approve", proposal_version=cancelled.proposal_version)
        saved = self.service.action(state.thread_id, approval)
        replay = self.service.action(state.thread_id, approval)
        self.assertEqual(saved.saved_journals, replay.saved_journals)
        self.assertCountEqual([row.transaction_id for row in saved.saved_journals],
                              [row.transaction_id for row in state.transactions[1:]])
        self.assertEqual(self.count(Journal), before + 2)
        ids = [row.journal_id for row in saved.saved_journals]
        with self.factory() as db:
            branch, actor = db.get(Branch, self.branch_id), db.get(User, self.user_id)
            query = ProfitLossQuery(date_from=day, date_to=day)
            self.assertEqual(get_profit_loss(db, query, branch).profit, Decimal("0.00"))
            lines = db.scalars(select(JournalDetail).where(JournalDetail.journal_id.in_(ids))).all()
            self.assertEqual(sum(row.debit for row in lines), Decimal("5750000.00"))
            self.assertEqual(sum(row.kredit for row in lines), Decimal("5750000.00"))
            for journal_id in ids:
                self.assertEqual(db.get(Journal, journal_id).status.value, "DRAFT")
                post_journal(db, journal_id, actor)
            self.assertEqual(get_profit_loss(db, query, branch).profit, Decimal("-750000.00"))
            ledger = get_ledger(db, LedgerQuery(account_code="1001", date_from=day, date_to=day), branch)
            self.assertEqual(ledger.summary.total_credit, "5750000.00")

    def test_stage08_concurrent_cancel_and_approve_choose_one_version(self):
        before = self.count(Journal)
        state = self.service.create(CreateThreadRequest(
            message="Pendapatan jasa tunai Rp100.000\nBayar listrik tunai Rp50.000", model_key="gpt"))
        barrier = Barrier(2)
        cancel = CancelTransactionAction(action="cancel_transaction", proposal_version=state.proposal_version,
                                         transaction_ids=[state.transactions[0].transaction_id])
        approve = ApproveAction(action="approve", proposal_version=state.proposal_version)

        def act(payload):
            service = AIAgentService(self.factory, self.user_id, self.branch_id, self.settings)
            barrier.wait(timeout=10)
            try:
                return service.action(state.thread_id, payload)
            except AgentServiceError as error:
                return error

        with ThreadPoolExecutor(max_workers=2) as executor:
            cancellation, approval = (executor.submit(act, item) for item in (cancel, approve))
            cancelled, approved = cancellation.result(timeout=30), approval.result(timeout=30)
        if isinstance(cancelled, AgentServiceError):
            self.assertEqual(cancelled.status, 409)
            self.assertEqual(approved.status, "DRAFT_SAVED")
            self.assertEqual(self.count(Journal), before + 2)
        else:
            self.assertEqual(approved.status, 409)
            self.assertEqual(self.count(Journal), before)
            result = self.service.action(state.thread_id, ApproveAction(
                action="approve", proposal_version=cancelled.proposal_version))
            self.assertEqual([journal.transaction_id for journal in result.saved_journals],
                             [state.transactions[1].transaction_id])
            self.assertEqual(self.count(Journal), before + 1)

    def test_stage08_restart_recovers_checkpoint_before_metadata_sync(self):
        state = self.service.create(CreateThreadRequest(
            message="Pendapatan jasa tunai Rp100.000\nBayar listrik tunai Rp50.000", model_key="gpt"))
        action = CancelTransactionAction(action="cancel_transaction", proposal_version=state.proposal_version,
                                         transaction_ids=[state.transactions[0].transaction_id])
        with patch.object(self.service.dependencies.store, "sync", side_effect=RuntimeError("metadata unavailable")):
            with self.assertRaisesRegex(RuntimeError, "metadata unavailable"):
                self.service.action(state.thread_id, action)
        restarted = AIAgentService(self.factory, self.user_id, self.branch_id, self.settings)
        latest = restarted.get_thread(state.thread_id)
        self.assertEqual(latest.proposal_version, state.proposal_version + 1)
        self.assertEqual(latest.transactions[0].status, "CANCELLED")
        with self.assertRaises(AgentServiceError) as stale:
            restarted.action(state.thread_id, action)
        self.assertEqual(stale.exception.code, "stale_version")
        result = restarted.action(state.thread_id, ApproveAction(
            action="approve", proposal_version=latest.proposal_version))
        self.assertEqual([journal.transaction_id for journal in result.saved_journals],
                         [state.transactions[1].transaction_id])


if __name__ == "__main__":
    unittest.main()
