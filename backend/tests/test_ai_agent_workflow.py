"""Workflow scenarios with controlled CoA and journal storage."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from app.services.ai_agent.graph.checkpointer import open_sqlite_checkpointer
from app.services.ai_agent.graph.workflow import WorkflowDependencies, WorkflowSession, build_workflow
from app.services.ai_agent.llm import LLMAdapter, ModelCatalog
from tests.ai_provider_responses import SDKResponses, make_settings
from app.services.ai_agent.schemas import AccountCandidate
from app.services.journals import service as journal_service
from app.services.journals.schemas import JournalDraftPayload


class FixedAccounts:
    entries = {
        "peralatan": ("1501", "Peralatan", "ASSET"),
        "kas": ("1001", "Kas", "ASSET"),
        "utang": ("2001", "Utang Usaha", "LIABILITY"),
        "beban listrik": ("6001", "Beban Listrik", "EXPENSE"),
        "bca": ("1002", "Bank BCA", "ASSET"),
        "pendapatan jasa": ("4001", "Pendapatan Jasa", "REVENUE"),
    }

    def search_active_accounts(self, query):
        row = self.entries.get(query.lower()) or next(
            (entry for entry in self.entries.values() if query.lower() in (entry[0], entry[1].lower())), None,
        )
        return [AccountCandidate(code=row[0], name=row[1], category=row[2])] if row else []


class FixedValidator:
    active = {entry[0] for entry in FixedAccounts.entries.values()}

    def validate_journal_proposal(self, proposal):
        journal_service._amounts(proposal)
        for index, line in enumerate(proposal.lines, 1):
            if line.account_code not in self.active:
                raise journal_service.JournalValidationError(f"baris {index}: akun nonaktif.")


class FixedStore:
    def __init__(self):
        self.rows = {}
        self.save_calls = 0

    def ensure(self, thread_id, title):
        self.rows.setdefault(thread_id, {"version": 0, "status": "PROCESSING", "saved": None})

    def sync(self, thread_id, status, version):
        row = self.rows[thread_id]
        row["status"] = status
        row["version"] = version

    def verify_owner(self, thread_id):
        if thread_id not in self.rows:
            raise ValueError("Unknown thread")

    def verify_action(self, thread_id, version, action=None):
        row = self.rows[thread_id]
        if row["version"] != version or row["status"] == "CANCELLED":
            raise ValueError("Stale action")

    def can_approve(self):
        return True

    def save(self, thread_id, version, transaction_ids, proposals):
        row = self.rows[thread_id]
        if row["saved"] is not None:
            return row["saved"]
        self.save_calls += 1
        for proposal in proposals:
            FixedValidator().validate_journal_proposal(proposal)
        row["saved"] = {
            transaction_id: {"journal_id": index, "transaction_code": f"TRX-{index}"}
            for index, transaction_id in enumerate(transaction_ids, 1)
        }
        row["status"] = "DRAFT_SAVED"
        return row["saved"]


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.path = Path(self.temp.name) / "checkpoints.sqlite"
        self.store = FixedStore()
        self.sdk = self.enterContext(SDKResponses())
        self.settings = make_settings()
        self.catalog = ModelCatalog(self.settings)
        self.dependencies = WorkflowDependencies(LLMAdapter(self.settings), FixedAccounts(), FixedValidator(), self.store)
        self.checkpoint = open_sqlite_checkpointer(self.path)
        self.saver = self.checkpoint.__enter__()
        self.workflow = WorkflowSession(build_workflow(self.dependencies, self.saver), self.store, self.catalog)

    def tearDown(self):
        self.checkpoint.__exit__(None, None, None)
        self.temp.cleanup()

    def test_batch_clarification_review_and_save(self):
        thread_id = str(uuid4())
        first_output = self.workflow.start({
            "thread_id": thread_id,
            "text": "Pembelian peralatan Rp4.000.000 dibayar tunai Rp1.000.000 dan sisanya utang\n"
            "Tagihan listrik Rp350.000 belum memiliki cara bayar\n"
            "Pendapatan jasa tunai Rp1.250.000",
        })
        state = self.workflow.state(thread_id)
        self.assertEqual([item["status"] for item in state["transactions"]], ["VALID", "NEEDS_CLARIFICATION", "VALID"])
        self.assertEqual(state["proposal_version"], 1)
        self.assertFalse(first_output["__interrupt__"][0].value["snapshot"]["can_approve"])
        self.assertEqual(self.store.save_calls, 0)
        target = state["transactions"][1]["transaction_id"]
        review_output = self.workflow.resume(thread_id, {
            "action": "clarify", "proposal_version": 1,
            "transaction_id": target, "answer": "transfer dari Bank BCA",
        })
        state = self.workflow.state(thread_id)
        self.assertEqual([item["status"] for item in state["transactions"]], ["VALID", "VALID", "VALID"])
        self.assertEqual(state["proposal_version"], 2)
        self.assertTrue(review_output["__interrupt__"][0].value["snapshot"]["can_approve"])
        with self.assertRaises(ValueError):
            self.workflow.resume(thread_id, {"action": "approve", "proposal_version": 1})
        self.workflow.resume(thread_id, {
            "action": "clarify", "proposal_version": 2,
            "transaction_id": target, "answer": "transfer dari Bank BCA",
        })
        self.assertEqual(self.workflow.state(thread_id)["proposal_version"], 2)
        self.workflow.resume(thread_id, {"action": "approve", "proposal_version": 2})
        state = self.workflow.state(thread_id)
        self.assertEqual(state["status"], "DRAFT_SAVED")
        self.assertEqual(len(state["saved_journals"]), 3)
        self.assertEqual(self.store.save_calls, 1)

    def test_checkpoint_reload_and_cancel(self):
        thread_id = str(uuid4())
        self.workflow.start({"thread_id": thread_id, "text": "Pendapatan jasa tunai Rp1.250.000"})
        self.checkpoint.__exit__(None, None, None)
        self.checkpoint = open_sqlite_checkpointer(self.path)
        self.saver = self.checkpoint.__enter__()
        self.workflow = WorkflowSession(build_workflow(self.dependencies, self.saver), self.store, self.catalog)
        self.assertEqual(self.workflow.state(thread_id)["proposal_version"], 1)
        self.assertEqual(self.workflow.state(thread_id)["messages"][0]["role"], "user")
        self.assertEqual(self.workflow.state(thread_id)["transactions"][0]["status"], "VALID")
        self.workflow.resume(thread_id, {"action": "cancel", "proposal_version": 1})
        self.assertEqual(self.workflow.state(thread_id)["status"], "CANCELLED")
        self.assertEqual(self.store.save_calls, 0)

    def test_provider_failure_mid_batch_keeps_completed_plan(self):
        thread_id = str(uuid4())

        def fail_at_third_call(_):
            if len(self.sdk.calls) == 3:
                self.sdk.failures = [TimeoutError()] * 2

        self.sdk.on_call = fail_at_third_call
        with self.assertRaisesRegex(RuntimeError, "batas retry"):
            self.workflow.start({"thread_id": thread_id,
                                 "text": "Pendapatan jasa tunai Rp100.000\nPendapatan jasa tunai Rp200.000"})
        state = self.workflow.state(thread_id)
        self.assertEqual([item["status"] for item in state["transactions"]], ["VALID", "CLASSIFIED"])
        before = state["transactions"][0]
        calls = len(self.sdk.calls)
        self.workflow.retry(thread_id)
        after = self.workflow.state(thread_id)
        self.assertEqual(after["transactions"][0], before)
        self.assertEqual(after["status"], "READY_FOR_REVIEW")
        self.assertEqual(len(self.sdk.calls) - calls, 1)

    def test_out_of_scope_and_domain_clarification(self):
        outside = str(uuid4())
        self.workflow.start({"thread_id": outside, "text": "Bagaimana cuaca hari ini?"})
        self.assertEqual(self.workflow.state(outside)["closure_reason"], "OUT_OF_SCOPE")
        ambiguous = str(uuid4())
        self.workflow.start({"thread_id": ambiguous, "text": "Catat ini"})
        self.workflow.resume(ambiguous, {
            "action": "clarify", "proposal_version": 0,
            "answer": "Pendapatan jasa tunai Rp1.250.000",
        })
        self.assertEqual(self.workflow.state(ambiguous)["transactions"][0]["status"], "VALID")

    def test_edit_keeps_last_valid_proposal_and_rejects_foreign_id(self):
        thread_id = str(uuid4())
        self.workflow.start({"thread_id": thread_id, "text": "Pendapatan jasa tunai Rp1.250.000"})
        state = self.workflow.state(thread_id)
        target = state["transactions"][0]["transaction_id"]
        original = state["transactions"][0]["proposal"]
        invalid = {**original, "lines": [dict(line) for line in original["lines"]]}
        invalid["lines"][1]["credit"] = "1000000.00"
        self.workflow.resume(thread_id, {
            "action": "edit", "proposal_version": 1,
            "transaction_id": target, "proposal": invalid,
        })
        state = self.workflow.state(thread_id)
        self.assertEqual(state["proposal_version"], 1)
        self.assertEqual(state["transactions"][0]["proposal"], original)
        self.assertTrue(state["transactions"][0]["edit_issues"])
        with self.assertRaises(ValueError):
            self.workflow.resume(thread_id, {
                "action": "edit", "proposal_version": 1,
                "transaction_id": str(uuid4()), "proposal": original,
            })
        valid = {**original, "description": "Pendapatan jasa yang dikoreksi"}
        self.workflow.resume(thread_id, {
            "action": "edit", "proposal_version": 1,
            "transaction_id": target, "proposal": valid,
        })
        self.assertEqual(self.workflow.state(thread_id)["proposal_version"], 2)

    def test_missing_active_account_blocks_approval(self):
        class NoBank(FixedAccounts):
            def search_active_accounts(self, query):
                return [] if query.lower() == "bca" else super().search_active_accounts(query)

        graph = build_workflow(
            WorkflowDependencies(LLMAdapter(self.settings), NoBank(), FixedValidator(), self.store), self.saver
        )
        workflow = WorkflowSession(graph, self.store, self.catalog)
        thread_id = str(uuid4())
        workflow.start({"thread_id": thread_id, "text": "Tagihan listrik Rp350.000 transfer dari Bank BCA"})
        state = workflow.state(thread_id)
        self.assertEqual(state["transactions"][0]["status"], "NEEDS_CORRECTION")
        with self.assertRaises(ValueError):
            workflow.resume(thread_id, {"action": "approve", "proposal_version": 1})
        self.assertEqual(self.store.save_calls, 0)

    def test_bounded_validation_retry(self):
        class OnceFailingValidator(FixedValidator):
            def __init__(self):
                self.calls = 0

            def validate_journal_proposal(self, proposal):
                self.calls += 1
                if self.calls == 1:
                    raise journal_service.JournalValidationError("Perlu revisi terbatas.")
                super().validate_journal_proposal(proposal)

        validator = OnceFailingValidator()
        graph = build_workflow(
            WorkflowDependencies(LLMAdapter(self.settings), FixedAccounts(), validator, self.store), self.saver
        )
        workflow = WorkflowSession(graph, self.store, self.catalog)
        thread_id = str(uuid4())
        workflow.start({"thread_id": thread_id, "text": "Pendapatan jasa tunai Rp1.250.000"})
        self.assertEqual(workflow.state(thread_id)["transactions"][0]["status"], "NEEDS_CORRECTION")
        self.assertEqual(validator.calls, 1)

    def test_all_incomplete_waits_in_parse_node(self):
        thread_id = str(uuid4())
        self.workflow.start({"thread_id": thread_id, "text": "Tagihan listrik Rp350.000"})
        state = self.workflow.state(thread_id)
        self.assertEqual(state["proposal_version"], 0)
        self.assertEqual(state["transactions"][0]["status"], "NEEDS_CLARIFICATION")
        self.assertEqual(self.workflow.graph.get_state(self.workflow._config(thread_id)).next, ("parse_and_clarify",))
        self.workflow.resume(thread_id, {
            "action": "clarify", "proposal_version": 0,
            "transaction_id": state["transactions"][0]["transaction_id"],
            "answer": "transfer dari Bank BCA",
        })
        self.assertEqual(self.workflow.state(thread_id)["transactions"][0]["status"], "VALID")

    def test_unknown_activity_clarification_keeps_known_amount_and_payment(self):
        thread_id = str(uuid4())
        self.workflow.start({"thread_id": thread_id, "text": "Catat transaksi tunai Rp100.000"})
        state = self.workflow.state(thread_id)
        target = state["transactions"][0]
        self.assertEqual(target["status"], "NEEDS_CLARIFICATION")
        self.assertFalse(state["can_approve"])
        # An ordinary explanation of the activity completes the missing fact;
        # the user does not have to repeat an already-known amount or payment.
        self.workflow.resume(thread_id, {
            "action": "clarify", "proposal_version": 0, "transaction_id": target["transaction_id"],
            "answer": "Ini pendapatan jasa yang diterima usaha.",
        })
        revised = self.workflow.state(thread_id)
        self.assertEqual(revised["transactions"][0]["transaction_id"], target["transaction_id"])
        self.assertEqual(revised["transactions"][0]["facts"]["amount"], "100000.00")
        self.assertEqual(revised["transactions"][0]["facts"]["payment"], "CASH")
        self.assertEqual(revised["transactions"][0]["proposal"]["lines"][1]["account_code"], "4001")
        self.assertEqual(revised["status"], "READY_FOR_REVIEW")
        self.assertTrue(revised["can_approve"])
        self.assertEqual(self.store.save_calls, 0)

    def test_balance_is_checked_per_journal(self):
        first = JournalDraftPayload(
            transaction_date="2026-11-29", description="Satu",
            lines=[
                {"account_code": "1001", "debit": "100.00", "credit": "0.00"},
                {"account_code": "4001", "debit": "0.00", "credit": "50.00"},
            ],
        )
        second = JournalDraftPayload(
            transaction_date="2026-11-29", description="Dua",
            lines=[
                {"account_code": "1001", "debit": "100.00", "credit": "0.00"},
                {"account_code": "4001", "debit": "0.00", "credit": "150.00"},
            ],
        )
        for proposal in (first, second):
            with self.assertRaises(journal_service.JournalValidationError):
                FixedValidator().validate_journal_proposal(proposal)

    def test_question_change_invalidates_old_action(self):
        thread_id = str(uuid4())
        self.workflow.start({"thread_id": thread_id, "text": "Tagihan listrik"})
        target = self.workflow.state(thread_id)["transactions"][0]["transaction_id"]
        self.workflow.resume(thread_id, {
            "action": "clarify", "proposal_version": 0,
            "transaction_id": target, "answer": "transfer dari Bank BCA",
        })
        self.assertEqual(self.workflow.state(thread_id)["proposal_version"], 1)
        with self.assertRaises(ValueError):
            self.workflow.resume(thread_id, {
                "action": "clarify", "proposal_version": 0,
                "transaction_id": target, "answer": "Rp350.000",
            })
        self.workflow.resume(thread_id, {
            "action": "clarify", "proposal_version": 1,
            "transaction_id": target, "answer": "Rp350.000",
        })
        self.assertEqual(self.workflow.state(thread_id)["proposal_version"], 2)


if __name__ == "__main__":
    unittest.main()
