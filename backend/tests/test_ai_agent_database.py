"""Opt-in MySQL integration test on a disposable database."""

import os
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import URL, create_engine, event, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.models.account import Account
from app.database.models.branch import Branch
from tests.branch_fixtures import account_by_code
from app.database.models.ai_agent_thread import AIAgentThread
from app.database.models.enums import (
    AccountCategory, AccountStatus, JournalSource, JournalStatus, NormalBalance, UserRole,
)
from app.database.models.journal import Journal, JournalIdempotency
from app.database.models.user import User
from app.database.session import get_engine
from app.services.ai_agent.graph.checkpointer import open_sqlite_checkpointer
from app.services.ai_agent.graph.workflow import WorkflowSession, build_workflow, database_dependencies
from app.services.ai_agent.llm import LLMAdapter, ModelCatalog
from tests.ai_provider_responses import SDKResponses, make_settings
from app.services.ai_agent.tools import SessionConflictError
from app.services.journals.schemas import JournalDraftPayload


@unittest.skipUnless(os.environ.get("RUN_AI_AGENT_DB_TEST") == "1", "MySQL test is opt-in")
class DatabaseWorkflowTests(unittest.TestCase):
    def test_atomic_batch_replay_and_rollback(self):
        self.enterContext(SDKResponses())
        ai_settings = make_settings()
        catalog = ModelCatalog(ai_settings)
        settings = get_settings()
        test_name = f"{settings.db_name[:35]}_ai_test_{uuid4().hex[:8]}"
        admin_url = URL.create(
            "mysql+pymysql", username=settings.db_user,
            password=settings.db_password.get_secret_value(), host=settings.db_host,
            port=settings.db_port, query={"charset": "utf8mb4"},
        )
        admin_engine = create_engine(admin_url, hide_parameters=True)
        quoted_name = admin_engine.dialect.identifier_preparer.quote(test_name)
        previous_name = os.environ.get("DB_NAME")
        created = False
        try:
            with admin_engine.begin() as connection:
                connection.exec_driver_sql(f"CREATE DATABASE {quoted_name} CHARACTER SET utf8mb4")
            created = True
            os.environ["DB_NAME"] = test_name
            get_settings.cache_clear()
            get_engine.cache_clear()
            command.upgrade(Config("alembic.ini"), "head")
            with Session(get_engine()) as db:
                branch = Branch(code="AI", name="AI Test")
                db.add(branch)
                db.flush()
                branch_id = branch.id
                actor = User(
                    nama="AI Test", email="ai-test@example.com", password_hash="unused",
                    role=UserRole.ACCOUNTANT, status=True, branch_id=branch_id,
                )
                db.add(actor)
                db.flush()
                user_id = actor.id
                for code, name, category, balance in (
                    ("1501", "Peralatan", AccountCategory.ASSET, NormalBalance.DEBIT),
                    ("1001", "Kas", AccountCategory.ASSET, NormalBalance.DEBIT),
                    ("2001", "Utang Usaha", AccountCategory.LIABILITY, NormalBalance.CREDIT),
                    ("6001", "Beban Listrik", AccountCategory.EXPENSE, NormalBalance.DEBIT),
                    ("1002", "Bank BCA", AccountCategory.ASSET, NormalBalance.DEBIT),
                    ("4001", "Pendapatan Jasa", AccountCategory.REVENUE, NormalBalance.CREDIT),
                ):
                    db.add(Account(
                        branch_id=branch_id, kode_akun=code, nama_akun=name, kategori_akun=category,
                        saldo_normal=balance, status=AccountStatus.ACTIVE,
                    ))
                db.commit()
            factory = lambda: Session(get_engine())
            dependencies = database_dependencies(factory, user_id, branch_id, LLMAdapter(ai_settings))
            with TemporaryDirectory() as directory:
                with open_sqlite_checkpointer(Path(directory) / "checkpoints.sqlite") as saver:
                    workflow = WorkflowSession(build_workflow(dependencies, saver), dependencies.store, catalog)
                    thread_id = str(uuid4())
                    workflow.start({
                        "thread_id": thread_id,
                        "text": "Pembelian peralatan Rp4.000.000 dibayar tunai Rp1.000.000 dan sisanya utang\n"
                        "Tagihan listrik Rp350.000 belum memiliki cara bayar\n"
                        "Pendapatan jasa tunai Rp1.250.000",
                    })
                    state = workflow.state(thread_id)
                    target = state["transactions"][1]["transaction_id"]
                    workflow.resume(thread_id, {
                        "action": "clarify", "proposal_version": 1,
                        "transaction_id": target, "answer": "transfer dari Bank BCA",
                    })
                    backup_path = Path(directory) / "checkpoint_before_approval.sqlite"
                    with closing(sqlite3.connect(backup_path)) as backup:
                        saver.conn.backup(backup)
                    workflow.resume(thread_id, {"action": "approve", "proposal_version": 2})
                    saved = workflow.state(thread_id)["saved_journals"]
                    self.assertEqual(len(saved), 3)
                    with open_sqlite_checkpointer(backup_path) as stale_saver:
                        stale_workflow = WorkflowSession(
                            build_workflow(dependencies, stale_saver), dependencies.store, catalog
                        )
                        stale_workflow.resume(thread_id, {"action": "approve", "proposal_version": 2})
                        self.assertEqual(stale_workflow.state(thread_id)["saved_journals"], saved)
                    with Session(get_engine()) as db:
                        journals = db.scalars(select(Journal).order_by(Journal.id)).all()
                        self.assertEqual(len(journals), 3)
                        self.assertTrue(all(j.status == JournalStatus.DRAFT and j.sumber == JournalSource.AI_AGENT for j in journals))
                        self.assertEqual(
                            [(line.kode_akun, str(line.debit), str(line.kredit)) for line in journals[0].details],
                            [("1501", "4000000.00", "0.00"), ("1001", "0.00", "1000000.00"), ("2001", "0.00", "3000000.00")],
                        )
                        self.assertEqual([line.kode_akun for line in journals[1].details], ["6001", "1002"])
                        self.assertEqual([line.kode_akun for line in journals[2].details], ["1001", "4001"])
                        self.assertEqual(db.get(AIAgentThread, thread_id).status, "DRAFT_SAVED")
                        self.assertEqual(db.scalar(select(func.count()).select_from(JournalIdempotency)), 1)
                        other = User(
                            nama="Other", email="other@example.com", password_hash="unused",
                            role=UserRole.ACCOUNTANT, status=True, branch_id=branch_id,
                        )
                        db.add(other)
                        db.commit()
                        other_id = other.id
                    other_dependencies = database_dependencies(factory, other_id, branch_id, LLMAdapter(ai_settings))
                    other_workflow = WorkflowSession(
                        build_workflow(other_dependencies, saver), other_dependencies.store, catalog
                    )
                    with self.assertRaises(SessionConflictError):
                        other_workflow.state(thread_id)
                    ids = [item["transaction_id"] for item in workflow.state(thread_id)["transactions"]]
                    proposals = [
                        JournalDraftPayload.model_validate(item["proposal"])
                        for item in workflow.state(thread_id)["transactions"]
                    ]
                    self.assertEqual(dependencies.store.save(thread_id, 2, ids, proposals), saved)

                    changed_thread = str(uuid4())
                    workflow.start({"thread_id": changed_thread, "text": "Pendapatan jasa tunai Rp1.250.000"})
                    with Session(get_engine()) as db:
                        account_by_code(db, "4001", branch_id).status = AccountStatus.INACTIVE
                        db.commit()
                    workflow.resume(changed_thread, {"action": "approve", "proposal_version": 1})
                    self.assertEqual(workflow.state(changed_thread)["status"], "NEEDS_CORRECTION")
                    with Session(get_engine()) as db:
                        self.assertEqual(db.scalar(select(func.count()).select_from(Journal)), 3)
                        self.assertIsNone(db.get(AIAgentThread, changed_thread).saved_journals)
                        account_by_code(db, "4001", branch_id).status = AccountStatus.ACTIVE
                        db.commit()

                    failing_thread = str(uuid4())
                    workflow.start({
                        "thread_id": failing_thread,
                        "text": "Pendapatan jasa tunai Rp1.250.000\nTagihan listrik Rp350.000 transfer dari Bank BCA",
                    })
                    inserts = [0]

                    def fail_second_insert(mapper, connection, target):
                        inserts[0] += 1
                        if inserts[0] == 2:
                            raise RuntimeError("Simulated failure after first journal")

                    event.listen(Journal, "before_insert", fail_second_insert)
                    try:
                        with self.assertRaises(RuntimeError):
                            workflow.resume(failing_thread, {"action": "approve", "proposal_version": 1})
                    finally:
                        event.remove(Journal, "before_insert", fail_second_insert)
                    with Session(get_engine()) as db:
                        self.assertEqual(db.scalar(select(func.count()).select_from(Journal)), 3)
                        self.assertIsNone(db.get(AIAgentThread, failing_thread).saved_journals)
                        self.assertEqual(db.scalar(select(func.count()).select_from(JournalIdempotency)), 1)
        finally:
            if created:
                get_engine().dispose()
                with admin_engine.begin() as connection:
                    connection.exec_driver_sql(f"DROP DATABASE {quoted_name}")
            admin_engine.dispose()
            if previous_name is None:
                os.environ.pop("DB_NAME", None)
            else:
                os.environ["DB_NAME"] = previous_name
            get_settings.cache_clear()
            get_engine.cache_clear()
