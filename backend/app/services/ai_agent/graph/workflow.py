from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import dataclass
import logging
from time import perf_counter
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from app.services.ai_agent.graph.nodes import AgentNodes
from app.services.ai_agent.graph.review_actions import resolve_review_command
from app.services.ai_agent.graph.state import AgentState, active_transactions, ready_for_approval
from app.services.ai_agent.journal_references import JournalReferenceLookup
from app.core.ai_config import LLM_NODES
from app.services.ai_agent.llm import AgentLLM, LLMAdapter, ModelCatalog
from app.services.ai_agent.schemas import TRANSACTION_ACTIONS, ResumeAction, StartInput
from app.services.ai_agent.tools import (
    AccountLookup,
    DatabaseAccountLookup,
    DatabaseJournalValidator,
    DatabaseThreadStore,
    JournalValidator,
    ThreadStore,
)

logger = logging.getLogger(f"uvicorn.error.{__name__}")

@dataclass
class WorkflowDependencies:
    llm: AgentLLM
    accounts: AccountLookup
    journals: JournalValidator
    store: ThreadStore
    reference_lookup: JournalReferenceLookup | None = None


def database_dependencies(
    db_factory: Callable, user_id: int, branch_id: int, llm: AgentLLM | None = None, *,
    references_enabled: bool = True,
) -> WorkflowDependencies:
    return WorkflowDependencies(
        llm=llm if llm is not None else LLMAdapter(),
        accounts=DatabaseAccountLookup(db_factory, user_id, branch_id),
        journals=DatabaseJournalValidator(db_factory, user_id, branch_id),
        store=DatabaseThreadStore(db_factory, user_id, branch_id),
        reference_lookup=JournalReferenceLookup(db_factory, user_id, branch_id) if references_enabled else None,
    )


def build_workflow(
    dependencies: WorkflowDependencies, checkpointer: Any, *,
    on_node_start: Callable[[str], None] | None = None,
):
    def run_node(name: str):
        def execute(state: AgentState, config: RunnableConfig):
            resolved = config.get("configurable", {}).get("ai_model_run")
            if resolved is None:
                raise ValueError("Jalankan graph melalui WorkflowSession agar pilihan model dibekukan per run.")
            use_model = config.get("configurable", {}).get("ai_use_model", True)
            llm = dependencies.llm.for_node(name, resolved) if use_model and resolved and name in LLM_NODES else None
            nodes = AgentNodes(llm, dependencies.accounts, dependencies.journals, dependencies.store,
                               references=dependencies.reference_lookup)
            if on_node_start is not None:
                on_node_start(name)
            started = perf_counter()
            try:
                result = getattr(nodes, name)(state)
            finally:
                logger.info("AI phase=%s thread=%s duration_ms=%.2f",
                            name, state["thread_id"], (perf_counter() - started) * 1000)
            result["model_selection"] = resolved
            if llm is not None and llm.events:
                result["model_usage"] = [*state.get("model_usage", []), *llm.events]
            return result
        return execute
    builder = StateGraph(AgentState)
    for name in (
        "input_domain_guard", "parse_and_clarify", "lookup_and_classify_accounts",
        "form_and_validate_journals", "human_review", "save_drafts_and_confirm",
    ):
        builder.add_node(name, run_node(name))
    builder.add_edge(START, "parse_and_clarify")
    builder.add_conditional_edges(
        "input_domain_guard", lambda state: state["route"],
        {"input_domain_guard": "input_domain_guard", "parse_and_clarify": "parse_and_clarify", "end": END},
    )
    builder.add_conditional_edges(
        "parse_and_clarify", lambda state: state["route"],
        {"parse_and_clarify": "parse_and_clarify", "lookup_and_classify_accounts": "lookup_and_classify_accounts",
         "human_review": "human_review", "end": END},
    )
    builder.add_edge("lookup_and_classify_accounts", "form_and_validate_journals")
    builder.add_conditional_edges(
        "form_and_validate_journals", lambda state: state["route"],
        {"form_and_validate_journals": "form_and_validate_journals", "human_review": "human_review"},
    )
    builder.add_conditional_edges(
        "human_review", lambda state: state["route"],
        {
            "parse_and_clarify": "parse_and_clarify",
            "form_and_validate_journals": "form_and_validate_journals",
            "save_drafts_and_confirm": "save_drafts_and_confirm",
            "end": END,
        },
    )
    builder.add_conditional_edges(
        "save_drafts_and_confirm", lambda state: state["route"],
        {"human_review": "human_review", "end": END},
    )
    return builder.compile(checkpointer=checkpointer)


class WorkflowSession:
    """Entry point that serializes actions and checks the trusted thread owner."""

    def __init__(self, graph: Any, store: ThreadStore, catalog: ModelCatalog | None = None, *,
                 serialize: bool = True, reference_lookup: JournalReferenceLookup | None = None):
        self.graph = graph
        self.store = store
        self.catalog = catalog
        self.serialize = serialize
        self.reference_lookup = reference_lookup

    def _invoke(self, payload, config: dict):
        with self.reference_lookup.run() if self.reference_lookup is not None else nullcontext():
            result = self.graph.invoke(payload, config)
        # Publish lifecycle changes only after the accepted batch has been checkpointed.
        self.sync_review_commit(result)
        return result

    def sync_review_commit(self, state: AgentState) -> None:
        if (version := state.get("review_commit_version")) is not None:
            self.store.sync(state["thread_id"], state["status"], version)

    @staticmethod
    def _config(thread_id: str) -> dict:
        return {"configurable": {"thread_id": thread_id}, "recursion_limit": 120}

    def _run_config(self, thread_id: str, model_key: str | None) -> dict:
        from app.core.config import get_settings
        catalog = self.catalog if self.catalog is not None else ModelCatalog(get_settings())
        config = self._config(thread_id)
        config["configurable"]["ai_model_run"] = catalog.resolve(model_key)
        return config

    def _lock(self, thread_id: str):
        if not self.serialize:
            return nullcontext()
        exclusive = getattr(self.store, "exclusive", None)
        return exclusive(thread_id) if exclusive is not None else nullcontext()

    def start(self, payload: StartInput | dict, *, model_key: str | None = None):
        start = StartInput.model_validate(payload)
        thread_id = str(start.thread_id)
        config = self._run_config(thread_id, model_key)
        with self._lock(thread_id):
            if self.graph.get_state(config).values:
                raise ValueError("Sesi sudah dimulai; gunakan resume dengan thread_id yang sama.")
            self.store.ensure(thread_id, start.text)
            initial: AgentState = {
                "thread_id": thread_id,
                "input_text": start.text,
                "messages": [],
                "transactions": [],
                "proposal_version": 0,
                "status": "PROCESSING",
                "saved_journals": None,
            }
            return self._invoke(initial, config)

    def resume(self, thread_id: str, payload: ResumeAction | dict, *, model_key: str | None = None):
        action = ResumeAction.model_validate(payload)
        config = self._config(thread_id)
        with self._lock(thread_id):
            self.store.verify_owner(thread_id)
            snapshot = self.graph.get_state(config)
            if not snapshot.next:
                raise ValueError("Sesi tidak sedang menunggu aksi.")
            if any(task.error for task in snapshot.tasks):
                raise ValueError("Panggilan sebelumnya gagal; gunakan retry pada thread_id yang sama.")
            if snapshot.values.get("thread_id") != thread_id:
                raise ValueError("thread_id checkpoint tidak cocok.")
            if self.serialize:
                self.sync_review_commit(snapshot.values)
            if action.proposal_version != snapshot.values.get("proposal_version", 0):
                raise ValueError("Versi usulan sudah berubah.")
            waiting_node = snapshot.next[0]
            items = snapshot.values.get("transactions", [])
            active = active_transactions(items)
            if action.action in TRANSACTION_ACTIONS:
                if not set(action.transaction_ids or ()) <= {item["transaction_id"] for item in items}:
                    raise ValueError("Transaksi tidak ditemukan dalam sesi.")
            if waiting_node == "input_domain_guard":
                if action.action not in {"clarify", "cancel"} or action.transaction_id:
                    raise ValueError("Sesi menunggu klarifikasi tingkat sesi.")
            elif waiting_node in {"parse_and_clarify", "human_review"}:
                if (action.action == "edit" or action.transaction_id is not None) and not any(
                    item["transaction_id"] == action.transaction_id
                    for item in snapshot.values.get("transactions", [])
                ):
                    raise ValueError("transaction_id tidak dikenal.")
                if action.action == "edit" and action.transaction_id not in {item["transaction_id"] for item in active}:
                    raise ValueError("Pulihkan transaksi sebelum mengedit usulan.")
                if waiting_node == "parse_and_clarify" and action.action not in {"clarify", "cancel", *TRANSACTION_ACTIONS}:
                    raise ValueError("Sesi menunggu klarifikasi transaksi.")
                if action.action == "approve" and not (
                    ready_for_approval(active) and self.store.can_approve()
                ):
                    raise ValueError("Batch belum valid atau pengguna tidak berhak menyetujui.")
            command = resolve_review_command(items, action, snapshot.values.get("pending_instruction"))
            if action.action == "clarify" and (
                command.needs_model if command is not None else bool(active) or not items
            ):
                config = self._run_config(thread_id, model_key)
            else:
                config["configurable"]["ai_model_run"] = snapshot.values.get("model_selection") or {}
                config["configurable"]["ai_use_model"] = False
            self.store.verify_action(thread_id, action.proposal_version, action.action)
            return self._invoke(Command(resume=action.model_dump(mode="json")), config)

    def retry(self, thread_id: str, *, model_key: str | None = None):
        """Retry an errored task with the last committed checkpoint, without a new action."""
        config = self._config(thread_id)
        with self._lock(thread_id):
            self.store.verify_owner(thread_id)
            snapshot = self.graph.get_state(config)
            if not snapshot.next or not any(task.error for task in snapshot.tasks):
                raise ValueError("Sesi tidak memiliki panggilan gagal untuk dicoba ulang.")
            if any(node in LLM_NODES for node in snapshot.next):
                config = self._run_config(thread_id, model_key)
            else:
                config["configurable"]["ai_model_run"] = snapshot.values.get("model_selection") or {}
            return self._invoke(None, config)

    def state(self, thread_id: str) -> AgentState:
        self.store.verify_owner(thread_id)
        config = self._config(thread_id)
        values = self.graph.get_state(config).values
        return values
