"""Opt-in service checks against a disposable MySQL database, never app data."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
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
from sqlalchemy import create_engine, event, func, inspect, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.models.account import Account
from app.database.models.ai_agent_thread import AIAgentThread
from app.database.models.enums import AccountCategory, AccountStatus, NormalBalance, UserRole
from app.database.models.journal import Journal, JournalIdempotency
from app.database.models.user import User
from app.services.ai_agent.schemas import ApproveAction, ClarifyAction, CreateThreadRequest
from app.services.ai_agent.service import AIAgentService, AgentServiceError
from tests.ai_provider_responses import SDKResponses, make_settings


@unittest.skipUnless(os.environ.get("RUN_AI_AGENT_DB_TEST") == "1", "MySQL service tests are opt-in")
class DatabaseServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        settings = get_settings()
        cls.test_name = f"{settings.db_name[:30]}_ai_api_test_{uuid4().hex[:8]}"
        cls.admin_engine = create_engine(settings.database_url.set(database=None), hide_parameters=True)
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
            actor = User(nama="API Test", email="api-test@example.com", password_hash="unused",
                         role=UserRole.ACCOUNTANT, status=True)
            db.add(actor)
            db.flush()
            cls.user_id = actor.id
            for code, name, category, normal in (
                ("1001", "Kas", AccountCategory.ASSET, NormalBalance.DEBIT),
                ("4001", "Pendapatan Jasa", AccountCategory.REVENUE, NormalBalance.CREDIT),
                ("6001", "Beban Listrik", AccountCategory.EXPENSE, NormalBalance.DEBIT),
            ):
                db.add(Account(kode_akun=code, nama_akun=name, kategori_akun=category,
                               saldo_normal=normal, status=AccountStatus.ACTIVE))
            db.commit()

    def setUp(self):
        self.sdk = self.enterContext(SDKResponses())
        self.directory = self.enterContext(TemporaryDirectory())
        self.settings = make_settings(ai_agent_checkpoint_path=Path(self.directory) / "checkpoints.sqlite")
        self.factory = lambda: Session(self.engine, autoflush=False, expire_on_commit=False)
        self.service = AIAgentService(self.factory, self.user_id, self.settings)

    def count(self, model):
        with self.factory() as db:
            return db.scalar(select(func.count()).select_from(model))

    def test_model_migration_and_downgrade_upgrade_on_test_database(self):
        self.assertIn("model_key", {column["name"] for column in inspect(self.engine).get_columns("ai_agent_threads")})
        with patch("app.database.session.get_engine", return_value=self.engine):
            command.downgrade(Config("alembic.ini"), "e6a4c2f90b13")
            self.assertNotIn("model_key", {column["name"] for column in inspect(self.engine).get_columns("ai_agent_threads")})
            command.upgrade(Config("alembic.ini"), "head")

    def test_concurrent_approval_restart_and_checkpoint_behind_commit(self):
        before = self.count(Journal)
        state = self.service.create(CreateThreadRequest(message="Pendapatan jasa tunai Rp100.000", model_key="gpt"))
        thread_id = state.thread_id
        backup = Path(self.directory) / "before_commit.sqlite"
        with closing(sqlite3.connect(self.settings.ai_agent_checkpoint_path)) as source, closing(sqlite3.connect(backup)) as target:
            source.backup(target)
        barrier = Barrier(2)

        def approve():
            service = AIAgentService(self.factory, self.user_id, self.settings)
            barrier.wait(timeout=10)
            return service.action(thread_id, ApproveAction(action="approve", proposal_version=1))

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(approve) for _ in range(2)]
            results = [future.result(timeout=30) for future in futures]
        self.assertEqual(results[0].saved_journals, results[1].saved_journals)
        self.assertEqual(self.count(Journal), before + 1)
        self.settings.ai_agent_checkpoint_path = backup
        restarted = AIAgentService(self.factory, self.user_id, self.settings)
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
            db.get(Account, "6001").status = AccountStatus.INACTIVE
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
                db.get(Account, "6001").status = AccountStatus.ACTIVE
                db.commit()

    def test_mysql_lock_blocks_model_change_during_processing(self):
        state = self.service.create(CreateThreadRequest(message="Tagihan listrik Rp350.000", model_key="gpt"))
        with self.service.dependencies.store.exclusive(state.thread_id):
            # A different service/connection represents another API worker.
            competing = AIAgentService(self.factory, self.user_id, self.settings)
            with self.assertRaises(AgentServiceError) as error:
                competing.update_model(state.thread_id, "grok")
            self.assertEqual(error.exception.status, 409)
        self.service.update_model(state.thread_id, "grok")
        reopened = AIAgentService(self.factory, self.user_id, self.settings).get_thread(state.thread_id)
        self.assertEqual(reopened.model_key, "grok")
        result = self.service.action(state.thread_id, ClarifyAction(
            action="clarify", proposal_version=0, transaction_id=state.transactions[0].transaction_id, answer="dibayar tunai"))
        self.assertTrue(result.can_approve)
        self.assertEqual(result.transactions[0].llm_origins[-1]["provider"], "xai")


if __name__ == "__main__":
    unittest.main()
