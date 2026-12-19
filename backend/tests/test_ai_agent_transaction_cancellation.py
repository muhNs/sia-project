"""Contract checks for cancellation on the existing graph and HTTP route."""

from copy import deepcopy
from uuid import uuid4

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from app.services.ai_agent.graph.workflow import WorkflowDependencies, WorkflowSession, build_workflow
from app.services.ai_agent.llm import AgentLLMError, ModelCatalog
from app.services.ai_agent.schemas import JournalPlan
from tests.ai_provider_responses import make_settings
from tests.test_ai_agent_revised_flow import AccountFixture, FakeLLM, StoreFixture, ValidatorFixture, _batch


PURCHASE = [
    {"role_id": "main", "purpose": "peralatan", "category": "ASSET"},
    {"role_id": "funds", "purpose": "kas", "category": "ASSET"},
]
ELECTRICITY = [
    {"role_id": "main", "purpose": "beban listrik", "category": "EXPENSE"},
    {"role_id": "funds", "purpose": "kas", "category": "ASSET"},
]
LOAN = [
    {"role_id": "main", "purpose": "bca", "category": "ASSET"},
    {"role_id": "funds", "purpose": "utang", "category": "LIABILITY"},
]


class FixtureProvider(FakeLLM):
    def __init__(self, transactions):
        self.parse_calls = []
        self.fail_plan = False
        super().__init__(self._parse, None)
        self.transactions = transactions

    def _parse(self, text, context):
        self.parse_calls.append((text, context))
        if not context:
            return {"transactions": self.transactions}
        if "pinjaman bank" in text.casefold():
            return _batch(text, "50000000", roles=LOAN)
        if "listrik" in text.casefold() and context.get("answer"):
            return _batch(text, "750000", roles=ELECTRICITY)
        raise AssertionError((text, context))

    def plan_journal(self, description, facts, roles, candidates, references):
        self.plan_calls.append(description)
        if self.fail_plan:
            raise AgentLLMError("provider fixture failed", code="provider_timeout", http_status=504)
        return JournalPlan.model_validate({"lines": [
            {"role_id": role["role_id"], "account_code": candidates[role["role_id"]][0]["code"],
             "side": "DEBIT" if index == 0 else "CREDIT", "amount_source": "total"}
            for index, role in enumerate(roles)
        ]})

    def interpret_revision(self, *_):
        raise AgentLLMError("provider fixture failed", code="provider_timeout", http_status=504)


class Harness:
    def __init__(self, *, all_waiting=False, legacy_checkpoint=False):
        waiting = _batch("Pinjaman bank 50 juta", "50000000", status="NEEDS_CLARIFICATION",
                         question="Rekening tujuan dana?", roles=LOAN)["transactions"][0]
        purchase = _batch("Beli bahan baku tunai", "5000000", roles=PURCHASE)["transactions"][0]
        electricity = _batch("Bayar listrik tunai", "750000", roles=ELECTRICITY)["transactions"][0]
        items = [waiting, purchase, electricity]
        if all_waiting:
            items = [{**item, "status": "NEEDS_CLARIFICATION", "question": "Cara bayar?"} for item in items]
        if legacy_checkpoint:
            items = [purchase, electricity]
        self.llm = FixtureProvider(items)
        self.validator = ValidatorFixture()
        self.store = StoreFixture()
        self.saver = InMemorySaver()
        self.settings = make_settings()
        self.flow = self.reopen()
        self.thread = str(uuid4())
        self.flow.start({"thread_id": self.thread, "text": "Batch sintetis"})
        if legacy_checkpoint:
            legacy = deepcopy(self.state["transactions"])
            for item in legacy:
                item.pop("sequence")
            self.flow.graph.update_state(self.flow._config(self.thread), {"transactions": legacy})

    def reopen(self):
        return WorkflowSession(build_workflow(
            WorkflowDependencies(self.llm, AccountFixture(), self.validator, self.store), self.saver),
            self.store, ModelCatalog(self.settings))

    @property
    def state(self):
        return self.flow.state(self.thread)

    def transact(self, action, *numbers, version=None, **fields):
        if numbers:
            fields["transaction_ids"] = [self.state["transactions"][index - 1]["transaction_id"] for index in numbers]
        return self.flow.resume(self.thread, {"action": action,
                                "proposal_version": self.state["proposal_version"] if version is None else version,
                                **fields})


def test_cancel_unresolved_item_and_save_only_active_balanced_proposals():
    h = Harness()
    initial = deepcopy(h.state)
    calls = (len(h.llm.parse_calls), len(h.llm.plan_calls))
    h.transact("cancel_transaction", 1)
    state = h.state
    assert state["proposal_version"] == initial["proposal_version"] + 1
    assert state["status"] == "READY_FOR_REVIEW" and state["can_approve"]
    assert [item["status"] for item in state["transactions"]] == ["CANCELLED", "VALID", "VALID"]
    assert state["transactions"][0]["facts"] == initial["transactions"][0]["facts"]
    assert state["transactions"][1:] == initial["transactions"][1:]
    assert "Rekening tujuan dana?" not in state["messages"][-1]["content"]
    assert h.store.save_calls == 0
    h.transact("cancel_transaction", 1)
    assert h.state["proposal_version"] == state["proposal_version"] and not h.state["affected_transaction_ids"]
    assert (len(h.llm.parse_calls), len(h.llm.plan_calls)) == calls
    with pytest.raises(ValueError, match="Versi"):
        h.transact("approve", version=initial["proposal_version"])
    h.transact("approve")
    assert list(h.state["saved_journals"]) == [item["transaction_id"] for item in initial["transactions"][1:]]
    assert h.store.save_calls == 1 and h.state["status"] == "DRAFT_SAVED"


def test_all_cancelled_can_restore_or_cancel_session_even_at_parse_interrupt():
    h = Harness(all_waiting=True)
    calls = len(h.llm.parse_calls)
    h.transact("cancel_transaction", 1, 2, 3)
    assert h.state["status"] != "CANCELLED" and not h.state["can_approve"]
    with pytest.raises(ValueError, match="Batch"):
        h.transact("approve")
    h.transact("restore_transaction", 1)
    assert h.state["transactions"][0]["status"] == "NEEDS_CLARIFICATION"
    h.transact("cancel")
    assert h.state["status"] == "CANCELLED"
    assert len(h.llm.parse_calls) == calls and h.store.save_calls == 0


def test_restore_checks_current_accounts_and_keeps_identity_across_restart():
    h = Harness(legacy_checkpoint=True)
    initial = deepcopy(h.state)
    h.transact("clarify", answer="Batalkan jurnal pertama")
    h.validator.active = h.validator.active - {"1501"}
    h.flow = h.reopen()
    h.transact("clarify", answer="Kembalikan transaksi yang tadi dibatalkan")
    result = h.state["transactions"][0]
    assert result["transaction_id"] == initial["transactions"][0]["transaction_id"]
    assert result["status"] == "NEEDS_CORRECTION" and not h.state["can_approve"]
    assert "nonaktif" in result["issues"][0]["message"]
    h.transact("cancel_transaction", 1)
    assert h.state["can_approve"]  # The unresolved restored item can be excluded again.


@pytest.mark.parametrize("answer", [
    "hapus transaksi 1 dan 3 dari usulan",
    "abaikan jurnal ke-1 dan jurnal ketiga",
    "jangan masukkan jurnal pertama, terakhir",
])
def test_natural_multi_target_keeps_sequence(answer):
    h = Harness()
    h.transact("clarify", answer=answer)
    assert [item["status"] for item in h.state["transactions"]] == ["CANCELLED", "VALID", "CANCELLED"]
    assert [item["sequence"] for item in h.state["transactions"]] == [1, 2, 3]


def test_pending_conflict_and_ambiguous_opt_out_never_choose_wrong_target():
    h = Harness()
    initial = deepcopy(h.state)
    with pytest.raises(ValueError, match="tidak ditemukan"):
        h.transact("cancel_transaction", transaction_ids=[initial["transactions"][0]["transaction_id"], "another-thread"])
    h.transact("clarify", answer="tidak perlu")
    h.transact("clarify", answer="Batalkan transaksi pertama",
               transaction_id=initial["transactions"][1]["transaction_id"])
    assert h.state["transactions"] == initial["transactions"]
    assert h.state["proposal_version"] == initial["proposal_version"]
    h.flow = h.reopen()
    h.transact("clarify", answer="transaksi ke dua")
    assert h.state["transactions"][1]["status"] == "CANCELLED"
    assert h.state["transactions"][0] == initial["transactions"][0]


def test_pending_replacement_flows_through_parse_and_validate():
    h = Harness(legacy_checkpoint=True)
    h.transact("clarify", answer="ubah menjadi pinjaman bank 50 juta")
    assert h.state["pending_instruction"]["text"].endswith("50 juta")
    initial = deepcopy(h.state["transactions"])
    h.flow = h.reopen()
    h.transact("clarify", answer="jurnal ke dua")
    assert h.llm.parse_calls[-1][1]["answer"] == "ubah menjadi pinjaman bank 50 juta"
    assert h.state["transactions"][0] == initial[0]
    assert h.state["transactions"][1]["facts"]["amount"] == "50000000.00"
    assert h.state["pending_instruction"] is None


def test_continue_and_mixed_revision_and_cancellation():
    h = Harness(legacy_checkpoint=True)
    h.transact("clarify", answer="abaikan transaksi pertama dan lanjutkan kedua")
    assert [item["status"] for item in h.state["transactions"]] == ["CANCELLED", "VALID"]
    h.transact("restore_transaction", 1)
    before = h.state["proposal_version"]
    h.transact("clarify", answer="batalkan transaksi pertama dan ubah nominal transaksi kedua menjadi 5 juta")
    assert h.state["transactions"][0]["status"] == "CANCELLED"
    assert h.state["transactions"][1]["facts"]["amount"] == "5000000.00"
    assert h.state["proposal_version"] == before + 1


def test_mixed_changes_are_atomic_on_validation_and_provider_failure_then_retry():
    h = Harness(legacy_checkpoint=True)
    initial = deepcopy(h.state)
    h.transact("clarify", answer="batalkan transaksi pertama dan ubah nominal transaksi pertama menjadi 5 juta")
    assert h.state["transactions"] == initial["transactions"]
    h.llm.fail_plan = True
    with pytest.raises(AgentLLMError, match="provider fixture failed"):
        h.transact("clarify", answer="batalkan transaksi pertama dan ubah transaksi kedua menjadi pinjaman bank 50 juta")
    assert h.state["transactions"] == initial["transactions"]
    assert h.state["proposal_version"] == initial["proposal_version"]
    h.llm.fail_plan = False
    h.flow = h.reopen()
    h.flow.retry(h.thread)
    assert h.state["transactions"][0]["status"] == "CANCELLED"
    assert h.state["transactions"][1]["facts"]["amount"] == "50000000.00"
    assert h.state["proposal_version"] == initial["proposal_version"] + 1
