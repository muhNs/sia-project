"""Contract checks for the two-stage, role-driven journal workflow."""

from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import pytest

from app.services.ai_agent.graph.checkpointer import open_sqlite_checkpointer
from app.services.ai_agent.graph.planning import make_proposal
from app.services.ai_agent.graph.revision import preserve_confirmed_facts
from app.services.ai_agent.graph.workflow import WorkflowDependencies, WorkflowSession, build_workflow
from app.services.ai_agent.schemas import AccountCandidate, JournalPlan, ParsedBatch, TransactionFacts
from tests.test_ai_agent_workflow import FixedStore, FixedValidator, FixedAccounts
from tests.ai_provider_responses import make_settings
from app.services.ai_agent.llm import ModelCatalog


class AccountFixture(FixedAccounts):
    entries = {**FixedAccounts.entries,
               "beban administrasi bank": ("6101", "Beban Administrasi Bank", "EXPENSE"),
               "bri": ("1003", "Bank BRI", "ASSET")}


class ValidatorFixture(FixedValidator):
    active = {entry[0] for entry in AccountFixture.entries.values()} | {"6201", "6301"}


class StoreFixture(FixedStore):
    def save(self, thread_id, version, transaction_ids, proposals):
        for proposal in proposals:
            ValidatorFixture().validate_journal_proposal(proposal)
        self.save_calls += 1
        saved = {key: {"journal_id": i, "transaction_code": f"TRX-{i}"}
                 for i, key in enumerate(transaction_ids, 1)}
        self.rows[thread_id]["saved"] = saved
        self.rows[thread_id]["status"] = "DRAFT_SAVED"
        return saved


class FakeLLM:
    origin = {"provider": "stub", "model_id": "two-stage"}
    events = []

    def __init__(self, parsed, plan):
        self.parsed = parsed
        self.plan = plan
        self.plan_calls = []

    def for_node(self, node, resolved):
        return self

    def parse_transactions(self, text, context=None):
        return ParsedBatch.model_validate(self.parsed(text, context) if callable(self.parsed) else self.parsed)

    def plan_journal(self, description, facts, roles, candidates, references):
        self.plan_calls.append((roles, candidates, references))
        return JournalPlan.model_validate(self.plan)


def _batch(description, amount="6500", status="PARSED", roles=None, question=None):
    return {"status": "IN_SCOPE", "transactions": [{
        "description": description, "status": status, "question": question,
        "facts": {"transaction_date": "2025-01-19", "amount": amount,
                  "payment": "BANK", "bank_name": "BRI", "prior_recognized": False},
        "account_roles": roles if roles is not None else [
            {"role_id": "fee", "purpose": "beban administrasi bank", "category": "EXPENSE"},
            {"role_id": "paying_bank", "purpose": "rekening BRI perusahaan", "category": "ASSET"}],
    }]}


def test_fee_plan_uses_parsed_roles_and_fact_amount():
    llm = FakeLLM(_batch("Biaya administrasi dipotong dari BRI Rp6.500"), {"lines": [
        {"role_id": "fee", "account_code": "6101", "side": "DEBIT", "amount_source": "total"},
        {"role_id": "paying_bank", "account_code": "1003", "side": "CREDIT", "amount_source": "total"}]})
    store = StoreFixture()
    with TemporaryDirectory() as directory, open_sqlite_checkpointer(Path(directory) / "state.sqlite") as saver:
        workflow = WorkflowSession(build_workflow(
            WorkflowDependencies(llm, AccountFixture(), ValidatorFixture(), store), saver),
            store, ModelCatalog(make_settings()))
        thread = str(uuid4())
        workflow.start({"thread_id": thread, "text": "Biaya administrasi dipotong dari BRI Rp6.500"})
        item = workflow.state(thread)["transactions"][0]
        assert item["status"] == "VALID"
        assert item["proposal"]["lines"][0]["debit"] == "6500.00"
        assert item["proposal"]["lines"][1]["credit"] == "6500.00"
        assert llm.plan_calls[0][1]["paying_bank"][0]["code"] == "1003"
        workflow.resume(thread, {"action": "approve", "proposal_version": 1})
        assert store.save_calls == 1


def test_multiple_candidates_are_chosen_by_ai_and_user_can_correct_account():
    class MultipleAccounts(AccountFixture):
        def search_active_accounts(self, query):
            rows = super().search_active_accounts(query)
            if query == "beban administrasi bank":
                rows.append(AccountCandidate(code="6201", name="Beban Lainnya", category="EXPENSE"))
            return rows

    llm = FakeLLM(_batch("Biaya administrasi BRI Rp6.500"), {"lines": [
        {"role_id": "fee", "account_code": "6101", "side": "DEBIT", "amount_source": "total"},
        {"role_id": "paying_bank", "account_code": "1003", "side": "CREDIT", "amount_source": "total"}]})
    store = StoreFixture()
    with TemporaryDirectory() as directory, open_sqlite_checkpointer(Path(directory) / "state.sqlite") as saver:
        workflow = WorkflowSession(build_workflow(
            WorkflowDependencies(llm, MultipleAccounts(), ValidatorFixture(), store), saver),
            store, ModelCatalog(make_settings()))
        thread = str(uuid4())
        workflow.start({"thread_id": thread, "text": "Biaya administrasi BRI Rp6.500"})
        state = workflow.state(thread)
        item = state["transactions"][0]
        assert item["status"] == "VALID"
        assert {row["code"] for row in item["candidates"]["fee"]} == {"6101", "6201"}
        assert len(llm.plan_calls) == 1
        corrected = {**item["proposal"], "transaction_date": "2025-01-20",
                     "lines": [{"account_code": "6301", "debit": "7000.00", "credit": "0.00"},
                               {"account_code": "1003", "debit": "0.00", "credit": "7000.00"}]}
        workflow.resume(thread, {"action": "edit", "proposal_version": 1,
                                 "transaction_id": item["transaction_id"], "proposal": corrected})
        state = workflow.state(thread)
        item = state["transactions"][0]
        assert state["proposal_version"] == 2
        assert item["proposal"]["lines"][0]["account_code"] == "6301"
        assert item["facts"]["amount"] == "7000.00"
        assert item["facts"]["transaction_date"] == "2025-01-20"


def test_out_of_scope_does_not_lookup_or_plan():
    llm = FakeLLM({"status": "OUT_OF_SCOPE", "response": "Saya hanya membantu jurnal umum.",
                   "transactions": []}, {"lines": []})
    store = FixedStore()
    with TemporaryDirectory() as directory, open_sqlite_checkpointer(Path(directory) / "state.sqlite") as saver:
        workflow = WorkflowSession(build_workflow(
            WorkflowDependencies(llm, AccountFixture(), ValidatorFixture(), store), saver),
            store, ModelCatalog(make_settings()))
        thread = str(uuid4())
        workflow.start({"thread_id": thread, "text": "Bagaimana cuaca?"})
        assert workflow.state(thread)["closure_reason"] == "OUT_OF_SCOPE"
        assert not llm.plan_calls


def test_foreign_account_and_changed_amount_are_rejected():
    item = {"description": "Biaya admin", "facts": TransactionFacts(
        transaction_date="2025-01-19", amount="Rp6.500").model_dump(mode="json"),
        "account_roles": _batch("x")["transactions"][0]["account_roles"],
        "candidates": {"fee": [{"code": "6101"}], "paying_bank": [{"code": "1003"}]}}
    with pytest.raises(ValueError, match="di luar kandidat"):
        make_proposal(item, JournalPlan.model_validate({"lines": [
            {"role_id": "fee", "account_code": "9999", "side": "DEBIT", "amount_source": "total"},
            {"role_id": "paying_bank", "account_code": "1003", "side": "CREDIT", "amount_source": "total"}]}))
    assert TransactionFacts(amount="3,250,000").amount == "3250000.00"
    assert TransactionFacts(amount="3,25 juta").amount == "3250000.00"
    lines = [
        {"role_id": "fee", "account_code": "6101", "side": "DEBIT", "amount_source": "total"},
        {"role_id": "paying_bank", "account_code": "1003", "side": "CREDIT", "amount_source": "total"},
    ]
    with pytest.raises(ValueError, match="sesuai nominal"):
        make_proposal(item, JournalPlan.model_validate({"lines": lines * 2}))


def test_clarification_does_not_replace_amount_or_date_without_evidence():
    original = TransactionFacts(amount="500000", transaction_date="2026-11-30")
    generated = TransactionFacts(amount="750000", transaction_date="2026-12-15", payment="BANK")
    result = preserve_confirmed_facts(original.model_dump(mode="json"), generated, "Dibayar lewat Bank BCA.")
    assert (result["amount"], result["transaction_date"], result["payment"]) == ("500000.00", "2026-11-30", "BANK")


def test_batch_clarification_updates_only_target_and_requires_new_version():
    ready = _batch("Biaya administrasi BRI Rp6.500")["transactions"][0]
    waiting = {**ready, "description": "Biaya administrasi BRI lainnya Rp7.000",
               "status": "NEEDS_CLARIFICATION", "question": "Sudah dicatat sebelumnya?",
               "facts": {**ready["facts"], "amount": "7000", "prior_recognized": None}}

    def parse(text, context):
        if context:
            return {"transactions": [{**waiting, "status": "PARSED", "question": None,
                                      "facts": {**waiting["facts"], "prior_recognized": False}}]}
        return {"transactions": [ready, waiting]}

    llm = FakeLLM(parse, {"lines": [
        {"role_id": "fee", "account_code": "6101", "side": "DEBIT", "amount_source": "total"},
        {"role_id": "paying_bank", "account_code": "1003", "side": "CREDIT", "amount_source": "total"}]})
    store = StoreFixture()
    with TemporaryDirectory() as directory, open_sqlite_checkpointer(Path(directory) / "state.sqlite") as saver:
        workflow = WorkflowSession(build_workflow(
            WorkflowDependencies(llm, AccountFixture(), ValidatorFixture(), store), saver),
            store, ModelCatalog(make_settings()))
        thread = str(uuid4())
        workflow.start({"thread_id": thread, "text": "Dua biaya administrasi BRI"})
        state = workflow.state(thread)
        assert [item["status"] for item in state["transactions"]] == ["VALID", "NEEDS_CLARIFICATION"]
        first = state["transactions"][0]["proposal"]
        second_id = state["transactions"][1]["transaction_id"]
        workflow.resume(thread, {"action": "clarify", "proposal_version": 1,
                                 "transaction_id": second_id, "answer": "Belum dicatat"})
        state = workflow.state(thread)
        assert state["proposal_version"] == 2
        assert state["transactions"][0]["proposal"] == first
        assert all(item["status"] == "VALID" for item in state["transactions"])
        with pytest.raises(ValueError, match="Versi"):
            workflow.resume(thread, {"action": "approve", "proposal_version": 1})
        workflow.resume(thread, {"action": "approve", "proposal_version": 2})
        assert store.save_calls == 1


@pytest.mark.parametrize("description,roles,codes,expected", [
    ("Gaji periode berjalan dibayar dari bank", [
        ("salary", "EXPENSE", "6102"), ("bank", "ASSET", "1003")],
     [("salary", "6102", "DEBIT"), ("bank", "1003", "CREDIT")], "3250000.00"),
    ("Gaji yang sudah diakui sebagai utang dibayar", [
        ("salary_due", "LIABILITY", "2101"), ("bank", "ASSET", "1003")],
     [("salary_due", "2101", "DEBIT"), ("bank", "1003", "CREDIT")], "3250000.00"),
    ("Pelanggan melunasi piutang lewat kas", [
        ("cash", "ASSET", "1001"), ("receivable", "ASSET", "1101")],
     [("cash", "1001", "DEBIT"), ("receivable", "1101", "CREDIT")], "3250000.00"),
])
def test_accounting_scenarios_keep_current_amount(description, roles, codes, expected):
    item = {"description": description, "facts": {
        "transaction_date": "2025-01-19", "amount": "3,250,000"},
        "account_roles": [{"role_id": role, "purpose": role, "category": category}
                          for role, category, _ in roles],
        "candidates": {role: [{"code": code}] for role, _, code in roles}}
    plan = JournalPlan.model_validate({"lines": [
        {"role_id": role, "account_code": code, "side": side, "amount_source": "total"}
        for role, code, side in codes]})
    proposal = make_proposal(item, plan)
    assert proposal.lines[0].debit == expected
    assert proposal.lines[1].credit == expected
    assert proposal.transaction_date.isoformat() == "2025-01-19"
