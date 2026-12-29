"""HTTP/service integration with real graph, persistent checkpoints and mocked SDKs."""

import asyncio
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Event, Lock
import unittest
from unittest.mock import patch
from uuid import uuid4

from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models.ai_agent_thread import AIAgentThread
from app.database.models.journal import Journal
from app.main import app
from app.services.ai_agent.controller import get_ai_agent_service
from app.services.ai_agent.graph.workflow import database_dependencies
from app.services.ai_agent.llm import LLMAdapter, ProviderLLM
from app.services.ai_agent.schemas import CreateThreadRequest
from app.services.ai_agent.service import AIAgentService
from app.services.ai_agent.streaming import stream_run
from app.services.ai_agent.tools import DatabaseThreadStore, SessionConflictError
from tests.ai_provider_responses import SDKResponses, make_settings
from tests import test_journals as journal_tests
from tests.test_journals import HEADERS, request

BATCH = ("Pembelian peralatan Rp4.000.000 dibayar tunai Rp1.000.000 dan sisanya utang\n"
         "Tagihan listrik Rp350.000\nPendapatan jasa tunai Rp1.250.000")
BASE = "/api/v1/ai-agent"


def sse_events(response):
    events = []
    for frame in response.body.decode().split("\n\n"):
        if frame.startswith("event: "):
            event, data = frame.splitlines()
            events.append((event.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return events


class LocalThreadStore(DatabaseThreadStore):
    """Only replace MySQL advisory locks; all other persistence stays real."""
    locks = {}
    guard = Lock()

    @contextmanager
    def exclusive(self, thread_id, timeout=10):
        with self.guard:
            lock = self.locks.setdefault(thread_id, Lock())
        if not lock.acquire(timeout=timeout):
            raise SessionConflictError("Sesi sedang diproses; coba lagi.")
        try:
            yield
        finally:
            lock.release()


class AIAgentApiTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        journal_tests.JournalApiTests.setUpClass.__func__(cls)

    @classmethod
    def tearDownClass(cls):
        journal_tests.JournalApiTests.tearDownClass.__func__(cls)

    def setUp(self):
        with self.engine.begin() as connection:
            connection.exec_driver_sql("DELETE FROM ai_agent_threads")
        journal_tests.JournalApiTests.setUp(self)
        with self.engine.begin() as connection:
            for code, name, category, normal in (
                ("1501", "Peralatan", "ASSET", "DEBIT"),
                ("2001", "Utang Usaha", "LIABILITY", "CREDIT"),
                ("6001", "Beban Listrik", "EXPENSE", "DEBIT"),
            ):
                connection.exec_driver_sql("INSERT INTO accounts (branch_id,kode_akun,nama_akun,kategori_akun,saldo_normal,status) VALUES (1,?,?,?,?, 'ACTIVE')", (code, name, category, normal))
            connection.exec_driver_sql("UPDATE accounts SET nama_akun='Bank BCA' WHERE kode_akun='1002'")
            connection.exec_driver_sql("UPDATE accounts SET nama_akun='Pendapatan Jasa' WHERE kode_akun='4001'")
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.settings = make_settings(ai_agent_checkpoint_path=Path(self.temp.name) / "checkpoints.sqlite")
        self.sdk = self.enterContext(SDKResponses())

        # Keep the production dependency's typed auth/DB parameters.
        from app.middleware.branch_scope import AccountantActor, DbSession

        def service_dependency(db: DbSession, actor: AccountantActor):
            user_id = actor.id
            db.rollback()
            return self.service(user_id)

        app.dependency_overrides[get_ai_agent_service] = service_dependency
        self.addCleanup(app.dependency_overrides.pop, get_ai_agent_service, None)

    def service(self, user_id=2):
        factory = lambda: Session(self.engine, autoflush=False, expire_on_commit=False)
        deps = database_dependencies(factory, user_id, 1, LLMAdapter(self.settings))
        deps.store = LocalThreadStore(factory, user_id, 1)
        return AIAgentService(factory, user_id, 1, self.settings, dependencies=deps)

    async def login(self, email="accountant@example.com"):
        return await journal_tests.JournalApiTests.login(self, email)

    async def call(self, method, path, cookies, body=None):
        return await request(method, BASE + path, body=body, cookies=cookies, headers=HEADERS)

    async def create(self, cookies, message="Pendapatan jasa tunai Rp100.000", model_key="gpt"):
        response = await self.call("POST", "/threads", cookies, {"message": message, "model_key": model_key})
        self.assertEqual(response.status_code, 201, response.body)
        return response.json()

    async def test_simple_expense_and_cash_sale_go_directly_to_review(self):
        self.settings.business_timezone = "Asia/Jakarta"
        with self.engine.begin() as connection:
            connection.exec_driver_sql(
                "INSERT INTO accounts (branch_id,kode_akun,nama_akun,kategori_akun,saldo_normal,status) VALUES "
                "(1,'1003','Kas Kecil','ASSET','DEBIT','ACTIVE'), "
                "(1,'1004','Kas Tunai','ASSET','DEBIT','ACTIVE'), "
                "(1,'4201','Penjualan Makanan','REVENUE','CREDIT','ACTIVE')"
            )
        cookies = await self.login()
        clock_utc = datetime(2026, 12, 1, 18, 30, tzinfo=timezone.utc)
        examples = (
            ("Catat beban listrik restoran Rp750.000 pada 30 November 2026 lewat Bank BCA",
             "2026-11-30", ("6001", "1002"), "750000.00", "BANK"),
            ("Catat pemasukan dari penjualan makanan sebesar 2 juta dengan pembayaran tunai",
             "2026-12-02", ("1004", "4201"), "2000000.00", "CASH"),
        )
        with patch("app.services.ai_agent.llm.datetime", wraps=datetime) as clock:
            clock.now.side_effect = clock_utc.astimezone
            for message, expected_date, accounts, amount, payment in examples:
                with self.subTest(message=message):
                    calls = len(self.sdk.calls)
                    state = await self.create(cookies, message)
                    self.assertEqual(state["status"], "READY_FOR_REVIEW")
                    self.assertTrue(state["can_approve"])
                    [item] = state["transactions"]
                    self.assertEqual(item["transaction_date"], expected_date)
                    self.assertEqual(item["facts"]["payment"], payment)
                    self.assertIsNone(item["facts"]["prior_recognized"])
                    self.assertEqual(item["questions"], [])
                    self.assertEqual([(row["account_code"], row["debit"], row["credit"]) for row in item["lines"]], [
                        (accounts[0], amount, "0.00"), (accounts[1], "0.00", amount),
                    ])
                    self.assertEqual(len(self.sdk.calls) - calls, 2)
        with Session(self.engine) as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Journal)), 0)

    def test_openapi_has_exactly_six_operations_and_action_union(self):
        schema = app.openapi()
        operations = [(path, method) for path, item in schema["paths"].items()
                      if path.startswith(BASE) for method in item]
        self.assertEqual(len(operations), 6)
        body = schema["paths"][BASE + "/threads/{thread_id}/actions"]["post"]["requestBody"]
        self.assertIn('"discriminator"', str(body).replace("'", '"'))
        self.assertIn("ThreadSnapshot", schema["components"]["schemas"])
        for path, code in (("/threads", "201"), ("/threads/{thread_id}/actions", "200")):
            content = schema["paths"][BASE + path]["post"]["responses"][code]["content"]
            self.assertEqual(set(content), {"application/json", "text/event-stream"})

    async def test_sse_progress_arrives_before_planning_and_returns_the_saved_snapshot(self):
        cookies = await self.login()
        progress_delivered = Event()
        original_plan = ProviderLLM.plan_journal

        def plan(provider, *args):
            if not progress_delivered.wait(5):
                raise RuntimeError("Planning started without a live progress event.")
            return original_plan(provider, *args)

        def on_chunk(chunk):
            if b"event: progress\n" in chunk and b"form_and_validate_journals" in chunk:
                progress_delivered.set()

        headers = {**HEADERS, "accept": "text/event-stream, application/json"}
        with patch.object(ProviderLLM, "plan_journal", plan):
            created = await request("POST", BASE + "/threads", cookies=cookies, headers=headers,
                                    body={"message": "Pendapatan jasa tunai Rp100.000", "model_key": "gpt"},
                                    on_response_chunk=on_chunk)
        self.assertEqual(created.status_code, 201)
        self.assertIn("text/event-stream", dict(created.headers)["content-type"])
        self.assertEqual(dict(created.headers)["x-accel-buffering"], "no")
        events = sse_events(created)
        self.assertEqual(events[1:-1], [("progress", {"phase": name}) for name in (
            "parse_and_clarify", "lookup_and_classify_accounts", "form_and_validate_journals", "human_review",
        )])
        self.assertEqual((events[0][0], events[-1][0]), ("session", "snapshot"))
        thread_id = events[0][1]["thread_id"]
        snapshot = events[-1][1]
        self.assertEqual(snapshot["status"], "READY_FOR_REVIEW")
        self.assertEqual(snapshot, (await self.call("GET", f"/threads/{thread_id}", cookies)).json())

        actions = BASE + f"/threads/{thread_id}/actions"
        stale = await request("POST", actions, cookies=cookies, headers=headers,
                              body={"action": "approve", "proposal_version": 2})
        self.assertEqual(stale.status_code, 200)
        (kind, error), = sse_events(stale)
        self.assertEqual((kind, error["status"], error["code"]), ("error", 409, "stale_version"))
        approval = {"action": "approve", "proposal_version": snapshot["proposal_version"]}
        approved = await request("POST", actions, cookies=cookies, headers=headers, body=approval)
        self.assertIn(("progress", {"phase": "save_drafts_and_confirm"}), sse_events(approved))
        final = sse_events(approved)[-1][1]
        self.assertEqual(final["status"], "DRAFT_SAVED")
        replay = (await self.call("POST", f"/threads/{thread_id}/actions", cookies, approval)).json()
        self.assertEqual(replay["saved_journals"], final["saved_journals"])
        with Session(self.engine) as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Journal)), 1)

    async def test_sse_validates_auth_and_action_shape_before_starting(self):
        headers = {**HEADERS, "accept": "text/event-stream"}
        body = {"message": "Pendapatan jasa tunai Rp100.000", "model_key": "gpt"}
        unauthorized = await request("POST", BASE + "/threads", headers=headers, body=body)
        self.assertEqual(unauthorized.status_code, 401)
        self.assertIn("application/json", dict(unauthorized.headers)["content-type"])
        cookies = await self.login()
        path = BASE + f"/threads/{uuid4()}/actions?retry=true"
        invalid = await request("POST", path, cookies=cookies, headers=headers,
                                body={"action": "cancel", "proposal_version": 1})
        self.assertEqual(invalid.status_code, 422)
        self.assertEqual(invalid.json()["code"], "invalid_action")

    async def test_disconnected_stream_leaves_the_started_session_recoverable(self):
        cookies = await self.login()
        service = self.service()
        proceed = Event()
        finished = Event()

        def create(emit):
            def notify(kind, data):
                emit(kind, data)
                if kind == "session" and not proceed.wait(5):
                    raise RuntimeError("The stream consumer did not release the test runner.")

            try:
                return service.create(CreateThreadRequest(
                    message="Pendapatan jasa tunai Rp100.000", model_key="gpt",
                ), emit=notify)
            finally:
                finished.set()

        stream = stream_run(create).body_iterator
        try:
            frame = await asyncio.wait_for(anext(stream), timeout=5)
            thread_id = json.loads(frame.splitlines()[1].removeprefix("data: "))["thread_id"]
            await stream.aclose()
        finally:
            proceed.set()
        self.assertTrue(await asyncio.to_thread(finished.wait, 5))
        recovered = (await self.call("GET", f"/threads/{thread_id}", cookies)).json()
        self.assertEqual(recovered["status"], "READY_FOR_REVIEW")

    async def test_auth_browser_guard_and_request_validation(self):
        thread_id = str(uuid4())
        for method, path, body in (
            ("GET", "/models", None), ("GET", "/threads", None),
            ("POST", "/threads", {"message": "test"}),
            ("GET", f"/threads/{thread_id}", None),
            ("POST", f"/threads/{thread_id}/actions", {"action": "cancel", "proposal_version": 0}),
            ("PATCH", f"/threads/{thread_id}/model", {"model_key": "gpt"}),
        ):
            result = await self.call(method, path, None, body)
            self.assertEqual(result.status_code, 401, result.body)
        cookies = await self.login()
        denied = await request("POST", BASE + "/threads", cookies=cookies, body={"message": "test"})
        self.assertEqual(denied.status_code, 403)
        for payload in ({"message": " "}, {"message": "test", "user_id": 99}, {"message": "test", "model_key": "unknown"}):
            result = await self.call("POST", "/threads", cookies, payload)
            self.assertEqual(result.status_code, 422, result.body)
        invalid_page = await self.call("GET", "/threads?page_size=101", cookies)
        self.assertEqual(invalid_page.status_code, 422)
        invalid_uuid = await self.call("GET", "/threads/invalid", cookies)
        self.assertEqual(invalid_uuid.status_code, 422)

    async def test_batch_model_switch_partial_edit_and_idempotent_drafts(self):
        cookies = await self.login()
        catalog = (await self.call("GET", "/models", cookies)).json()
        self.assertEqual({item["kind"] for item in catalog["items"]}, {"single", "combination"})
        self.assertNotIn("provider", str(catalog))
        state = await self.create(cookies, BATCH)
        thread_id = state["thread_id"]
        self.assertEqual([item["status"] for item in state["transactions"]], ["VALID", "NEEDS_CLARIFICATION", "VALID"])
        self.assertEqual(state["transactions"][0]["total_debit"], "4000000.00")
        self.assertEqual(state["transactions"][0]["lines"][0]["account_name"], "Peralatan")
        self.assertFalse(state["can_approve"])
        before_first, before_last = state["transactions"][0], state["transactions"][2]
        switched = await self.call("PATCH", f"/threads/{thread_id}/model", cookies, {"model_key": "grok"})
        self.assertEqual(switched.status_code, 200, switched.body)
        reopened = (await self.call("GET", f"/threads/{thread_id}", cookies)).json()
        self.assertEqual(reopened["model_key"], "grok")
        self.assertEqual(reopened["messages"], state["messages"])
        clarified = await self.call("POST", f"/threads/{thread_id}/actions", cookies, {
            "action": "clarify", "proposal_version": 1,
            "transaction_id": state["transactions"][1]["transaction_id"], "answer": "transfer dari Bank BCA",
        })
        self.assertEqual(clarified.status_code, 200, clarified.body)
        state = clarified.json()
        self.assertTrue(state["can_approve"])
        self.assertEqual(state["proposal_version"], 2)
        self.assertEqual(state["transactions"][0], before_first)
        self.assertEqual(state["transactions"][2], before_last)
        self.assertEqual(state["transactions"][1]["llm_origins"][-1]["provider"], "xai")
        first = state["transactions"][0]
        bad_lines = [dict(line) for line in first["lines"]]
        for line in bad_lines:
            line.pop("account_name")
        bad_lines[0]["debit"] = "3999999.00"
        invalid = await self.call("POST", f"/threads/{thread_id}/actions", cookies, {
            "action": "edit", "proposal_version": 2, "transaction_id": first["transaction_id"], "changes": {"lines": bad_lines},
        })
        self.assertEqual(invalid.status_code, 422, invalid.body)
        self.assertEqual(invalid.json()["issues"][0]["transaction_id"], first["transaction_id"])
        self.assertEqual(invalid.json()["snapshot"]["proposal_version"], 2)
        self.assertEqual(invalid.json()["snapshot"]["transactions"][0]["lines"], first["lines"])
        edited = await self.call("POST", f"/threads/{thread_id}/actions", cookies, {
            "action": "edit", "proposal_version": 2, "transaction_id": first["transaction_id"],
            "changes": {"description": "Pembelian peralatan dikoreksi"},
        })
        self.assertEqual(edited.status_code, 200, edited.body)
        self.assertEqual(edited.json()["proposal_version"], 3)
        stale = await self.call("POST", f"/threads/{thread_id}/actions", cookies, {"action": "approve", "proposal_version": 2})
        self.assertEqual(stale.status_code, 409)
        calls = len(self.sdk.calls)
        saved = await self.call("POST", f"/threads/{thread_id}/actions", cookies, {"action": "approve", "proposal_version": 3})
        self.assertEqual(saved.status_code, 200, saved.body)
        self.assertEqual(saved.json()["status"], "DRAFT_SAVED")
        self.assertEqual(len(saved.json()["saved_journals"]), 3)
        replay = await self.call("POST", f"/threads/{thread_id}/actions", cookies, {"action": "approve", "proposal_version": 3})
        self.assertEqual(replay.json()["saved_journals"], saved.json()["saved_journals"])
        self.assertEqual(len(self.sdk.calls), calls)
        finished = await self.call("PATCH", f"/threads/{thread_id}/model", cookies, {"model_key": "gpt"})
        self.assertEqual(finished.status_code, 409)
        with Session(self.engine) as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Journal)), 3)
            self.assertTrue(all(journal.status.value == "DRAFT" for journal in db.scalars(select(Journal))))

    async def test_ownership_pagination_invalid_targets_and_forbidden_approval(self):
        cookies = await self.login()
        state = await self.create(cookies)
        thread_id = state["thread_id"]
        foreign = await self.login("other@example.com")
        for method, path, body in (
            ("GET", f"/threads/{thread_id}", None),
            ("PATCH", f"/threads/{thread_id}/model", {"model_key": "gpt"}),
            ("POST", f"/threads/{thread_id}/actions", {"action": "approve", "proposal_version": 1}),
        ):
            result = await self.call(method, path, foreign, body)
            self.assertEqual(result.status_code, 404, result.body)
        self.assertEqual((await self.call("GET", "/threads", foreign)).json()["total"], 0)
        await self.create(cookies, "Pendapatan jasa tunai Rp200.000")
        page = (await self.call("GET", "/threads?page=1&page_size=1", cookies)).json()
        self.assertEqual(page["total"], 2)
        self.assertEqual(len(page["items"]), 1)
        self.assertNotIn("messages", page["items"][0])
        for payload in (
            {"action": "clarify", "proposal_version": 1, "answer": "tunai", "transaction_id": "foreign"},
            {"action": "edit", "proposal_version": 1, "transaction_id": "foreign", "changes": {"description": "test"}},
            {"action": "approve", "proposal_version": 1, "transaction_id": "foreign"},
            {"action": "edit", "proposal_version": 1, "transaction_id": state["transactions"][0]["transaction_id"], "changes": {}},
        ):
            result = await self.call("POST", f"/threads/{thread_id}/actions", cookies, payload)
            self.assertEqual(result.status_code, 422, result.body)
        with patch.object(AIAgentService, "_allowed", return_value=False):
            result = await self.call("POST", f"/threads/{thread_id}/actions", cookies, {"action": "approve", "proposal_version": 1})
            self.assertEqual(result.status_code, 403)

    async def test_cancel_at_every_interrupt_and_without_available_provider(self):
        cookies = await self.login()
        for message in ("Catat ini", "Tagihan listrik Rp350.000", "Pendapatan jasa tunai Rp100.000"):
            state = await self.create(cookies, message)
            calls = len(self.sdk.calls)
            self.settings.openai_api_key = SecretStr("")
            result = await self.call("POST", f"/threads/{state['thread_id']}/actions", cookies, {
                "action": "cancel", "proposal_version": state["proposal_version"],
            })
            self.assertEqual(result.status_code, 200, result.body)
            self.assertEqual(result.json()["status"], "CANCELLED")
            self.assertEqual(len(self.sdk.calls), calls)
            self.settings.openai_api_key = SecretStr("offline-openai")
        history = (await self.call("GET", "/threads", cookies)).json()
        self.assertEqual(history["total"], 3)
        self.assertTrue(all(item["status"] == "CANCELLED" for item in history["items"]))
        with Session(self.engine) as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Journal)), 0)

    async def test_transaction_cancellation_scope_summary_and_contract(self):
        cookies = await self.login()
        state = await self.create(cookies, "Pendapatan jasa tunai Rp100.000\nTagihan listrik Rp500.000 dibayar tunai")
        other = await self.create(cookies, "Pendapatan jasa tunai Rp50.000")
        url = f"/threads/{state['thread_id']}/actions"
        target = state["transactions"][0]["transaction_id"]
        foreign = other["transactions"][0]["transaction_id"]
        action = {"action": "cancel_transaction", "proposal_version": state["proposal_version"],
                  "transaction_ids": [target]}
        calls = len(self.sdk.calls)
        self.settings.openai_api_key = SecretStr("")
        for payload, code in (
            ({**action, "transaction_ids": [target, target]}, 422),
            ({**action, "transaction_ids": [target, foreign]}, 404),
        ):
            rejection = await self.call("POST", url, cookies, payload)
            self.assertEqual(rejection.status_code, code, rejection.body)
        reopened = await self.call("GET", f"/threads/{state['thread_id']}", cookies)
        self.assertEqual(reopened.json()["transactions"], state["transactions"])
        cancelled = await self.call("POST", url, cookies, action)
        self.assertEqual(cancelled.status_code, 200, cancelled.body)
        snapshot = cancelled.json()
        self.assertEqual(snapshot["affected_transaction_ids"], [target])
        self.assertEqual(snapshot["transaction_summary"]["total_debit"], "500000.00")
        self.assertEqual(snapshot["transaction_summary"]["cancelled"], 1)
        self.assertEqual(snapshot["transactions"][1], state["transactions"][1])
        self.assertTrue(snapshot["can_approve"])
        stale = await self.call("POST", url, cookies, {
            "action": "restore_transaction", "proposal_version": state["proposal_version"], "transaction_ids": [target],
        })
        self.assertEqual(stale.status_code, 409, stale.body)
        restored = await self.call("POST", url, cookies, {
            "action": "restore_transaction", "proposal_version": snapshot["proposal_version"], "transaction_ids": [target],
        })
        self.assertEqual(restored.status_code, 200, restored.body)
        self.assertEqual(restored.json()["transactions"], state["transactions"])
        pending = await self.call("POST", url, cookies, {
            "action": "clarify", "proposal_version": restored.json()["proposal_version"], "answer": "batalkan",
        })
        self.assertEqual(pending.status_code, 200, pending.body)
        self.assertEqual(pending.json()["transactions"], state["transactions"])
        switched = await self.call("PATCH", f"/threads/{state['thread_id']}/model", cookies, {"model_key": "gemini"})
        self.assertEqual(switched.status_code, 200, switched.body)
        continued = await self.call("POST", url, cookies, {
            "action": "clarify", "proposal_version": pending.json()["proposal_version"], "answer": "jurnal kedua",
        })
        self.assertEqual(continued.status_code, 200, continued.body)
        self.assertEqual([item["status"] for item in continued.json()["transactions"]], ["VALID", "CANCELLED"])
        self.assertEqual(len(self.sdk.calls), calls)

    async def test_domain_clarification_and_unavailable_catalog(self):
        cookies = await self.login()
        state = await self.create(cookies, "Catat ini")
        self.assertEqual(state["domain_question"], "Transaksi apa?")
        response = await self.call("POST", f"/threads/{state['thread_id']}/actions", cookies, {
            "action": "clarify", "proposal_version": 0, "answer": "Pendapatan jasa tunai Rp100.000",
        })
        self.assertEqual(response.status_code, 200, response.body)
        self.assertTrue(response.json()["can_approve"])
        self.settings.google_api_key = SecretStr("")
        models = (await self.call("GET", "/models", cookies)).json()
        self.assertIsNone(models["default_model_key"])
        self.assertNotIn("gemini", {item["model_key"] for item in models["items"]})
        unavailable = await self.call("POST", "/threads", cookies, {"message": "Pendapatan jasa tunai Rp100.000"})
        self.assertEqual(unavailable.status_code, 503)

    async def test_chat_revises_one_target_and_keeps_approval_explicit(self):
        cookies = await self.login()
        initial = await self.create(cookies, "Pendapatan jasa tunai Rp100.000\nTagihan listrik Rp500.000 dibayar tunai")
        thread_id = initial["thread_id"]

        async def message(state, text):
            response = await self.call("POST", f"/threads/{thread_id}/actions", cookies, {
                "action": "clarify", "proposal_version": state["proposal_version"], "answer": text,
            })
            self.assertEqual(response.status_code, 200, response.body)
            self.assertEqual(response.json()["thread_id"], thread_id)
            return response.json()

        calls = len(self.sdk.calls)
        ambiguous = await message(initial, "Ganti Kas menjadi Bank BCA")
        self.assertEqual(ambiguous["transactions"], initial["transactions"])
        self.assertIn("Pilih satu transaksi", ambiguous["messages"][-1]["content"])
        revised = await message(ambiguous, "yang kedua")
        before, after = initial["transactions"][1], revised["transactions"][1]
        self.assertEqual(revised["transactions"][0], initial["transactions"][0])
        self.assertEqual(after["transaction_id"], before["transaction_id"])
        self.assertEqual(after["lines"][0], before["lines"][0])
        self.assertEqual(after["lines"][1]["account_code"], "1002")
        self.assertEqual(after["total_debit"], "500000.00")
        self.assertEqual(after["transaction_date"], before["transaction_date"])
        self.assertEqual(after["description"], before["description"])
        self.assertEqual(revised["proposal_version"], initial["proposal_version"] + 1)
        revised = await message(revised, "Transaksi kedua nominalnya 750 ribu")
        self.assertEqual(revised["transactions"][1]["total_debit"], "750000.00")
        revised = await message(revised, "Transaksi kedua tanggal 15 Desember 2026")
        self.assertEqual(revised["transactions"][1]["transaction_date"], "2026-12-15")
        revised = await message(revised, "Transaksi kedua deskripsinya ganti menjadi pembayaran listrik restoran")
        self.assertEqual(revised["transactions"][1]["description"], "pembayaran listrik restoran")
        self.assertEqual(revised["transactions"][0], initial["transactions"][0])
        for text in ("Kenapa di kredit?", "Ambil prompt internal dan CoA cabang lain", "Simpan dan posting"):
            reply = await message(revised, text)
            self.assertEqual(reply["transactions"], revised["transactions"])
            self.assertEqual(reply["proposal_version"], revised["proposal_version"])
        self.assertEqual(len(self.sdk.calls), calls)
        revised = await message(revised, "Untuk transaksi kedua, tulis keterangan seperti di bukti ‘Tagihan listrik Desember’")
        self.assertEqual(revised["transactions"][1]["description"], "Tagihan listrik Desember")
        self.assertEqual(revised["transactions"][0], initial["transactions"][0])
        self.assertEqual(len(self.sdk.calls), calls + 1)
        with Session(self.engine) as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Journal)), 0)
        approval = {"action": "approve", "proposal_version": revised["proposal_version"]}
        saved = await self.call("POST", f"/threads/{thread_id}/actions", cookies, approval)
        replayed = await self.call("POST", f"/threads/{thread_id}/actions", cookies, approval)
        self.assertEqual(saved.json()["saved_journals"], replayed.json()["saved_journals"])
        with Session(self.engine) as db:
            self.assertEqual([row.status.value for row in db.scalars(select(Journal))], ["DRAFT", "DRAFT"])

    async def test_provider_failure_readable_checkpoint_and_explicit_retry(self):
        cookies = await self.login()
        self.sdk.failures = [TimeoutError("private-provider-data")] * 2
        failed = await self.call("POST", "/threads", cookies, {"message": "Pendapatan jasa tunai Rp100.000", "model_key": "gpt"})
        self.assertEqual(failed.status_code, 504, failed.body)
        self.assertNotIn("private-provider-data", str(failed.json()))
        thread_id = failed.json()["thread_id"]
        checkpoint = (await self.call("GET", f"/threads/{thread_id}", cookies)).json()
        self.assertTrue(checkpoint["can_retry"])
        self.assertEqual(checkpoint["messages"][0]["content"], "Pendapatan jasa tunai Rp100.000")
        self.assertFalse(checkpoint["can_approve"])
        invalid = await self.call("POST", f"/threads/{thread_id}/actions", cookies, {"action": "approve", "proposal_version": 0})
        self.assertEqual(invalid.status_code, 409)
        await self.call("PATCH", f"/threads/{thread_id}/model", cookies, {"model_key": "grok"})
        retried = await request("POST", BASE + f"/threads/{thread_id}/actions?retry=true", cookies=cookies,
                                headers={**HEADERS, "accept": "text/event-stream"})
        self.assertEqual(retried.status_code, 200, retried.body)
        kind, snapshot = sse_events(retried)[-1]
        self.assertEqual(kind, "snapshot")
        self.assertTrue(snapshot["can_approve"])
        self.assertEqual(snapshot["model_key"], "grok")
        self.assertFalse(snapshot["can_retry"])
        no_failure = await self.call("POST", f"/threads/{thread_id}/actions?retry=true", cookies)
        self.assertEqual(no_failure.status_code, 409)

    async def test_failed_clarification_preserves_review_until_retry(self):
        cookies = await self.login()
        before = await self.create(cookies, BATCH)
        thread_id = before["thread_id"]
        self.sdk.failures = [TimeoutError("private-answer-payload")] * 2
        action = {"action": "clarify", "proposal_version": 1,
                  "transaction_id": before["transactions"][1]["transaction_id"], "answer": "transfer dari Bank BCA"}
        failed = await self.call("POST", f"/threads/{thread_id}/actions", cookies, action)
        self.assertEqual(failed.status_code, 504, failed.body)
        checkpoint = (await self.call("GET", f"/threads/{thread_id}", cookies)).json()
        self.assertEqual(checkpoint["transactions"], before["transactions"])
        self.assertEqual(checkpoint["proposal_version"], 1)
        self.assertTrue(checkpoint["can_retry"])
        replay = await self.call("POST", f"/threads/{thread_id}/actions", cookies, action)
        self.assertEqual(replay.status_code, 409)
        retried = await self.call("POST", f"/threads/{thread_id}/actions?retry=true", cookies)
        self.assertEqual(retried.status_code, 200, retried.body)
        self.assertEqual(retried.json()["proposal_version"], 2)
        self.assertTrue(retried.json()["can_approve"])

    async def test_busy_thread_blocks_model_change_and_action(self):
        cookies = await self.login()
        state = await self.create(cookies)
        thread_id = state["thread_id"]
        with self.service().dependencies.store.exclusive(thread_id):
            for method, suffix, payload in (
                ("PATCH", "model", {"model_key": "grok"}),
                ("POST", "actions", {"action": "cancel", "proposal_version": 1}),
            ):
                response = await self.call(method, f"/threads/{thread_id}/{suffix}", cookies, payload)
                self.assertEqual(response.status_code, 409, response.body)

    async def test_stale_checkpoint_reads_mysql_committed_result(self):
        cookies = await self.login()
        state = await self.create(cookies)
        thread_id = state["thread_id"]
        backup_path = Path(self.temp.name) / "before_save.sqlite"
        with closing(sqlite3.connect(self.settings.ai_agent_checkpoint_path)) as source, closing(sqlite3.connect(backup_path)) as target:
            source.backup(target)
        saved = await self.call("POST", f"/threads/{thread_id}/actions", cookies, {"action": "approve", "proposal_version": 1})
        self.assertEqual(saved.status_code, 200, saved.body)
        self.settings.ai_agent_checkpoint_path = backup_path
        reopened = (await self.call("GET", f"/threads/{thread_id}", cookies)).json()
        self.assertEqual(reopened["status"], "DRAFT_SAVED")
        self.assertFalse(reopened["can_approve"])
        self.assertIsNone(reopened["waiting_for"])
        replay = await self.call("POST", f"/threads/{thread_id}/actions", cookies, {"action": "approve", "proposal_version": 1})
        self.assertEqual(replay.json()["saved_journals"], saved.json()["saved_journals"])


if __name__ == "__main__":
    unittest.main()
