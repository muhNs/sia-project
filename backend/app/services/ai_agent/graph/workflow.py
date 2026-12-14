from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import dataclass
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from app.services.ai_agent.graph.nodes import AgentNodes
from app.services.ai_agent.graph.state import AgentState
from app.core.ai_config import LLM_NODES
from app.services.ai_agent.llm import AgentLLM, LLMAdapter, ModelCatalog
from app.services.ai_agent.schemas import ResumeAction, StartInput
from app.services.ai_agent.tools import (
    AccountLookup,
    DatabaseAccountLookup,
    DatabaseJournalValidator,
    DatabaseThreadStore,
    JournalValidator,
    ThreadStore,
)


@dataclass
class WorkflowDependencies:
    llm: AgentLLM
    accounts: AccountLookup
    journals: JournalValidator
    store: ThreadStore


def database_dependencies(db_factory: Callable, user_id: int, llm: AgentLLM | None = None) -> WorkflowDependencies:
    return WorkflowDependencies(
        llm=llm if llm is not None else LLMAdapter(),
        accounts=DatabaseAccountLookup(db_factory),
        journals=DatabaseJournalValidator(db_factory),
        store=DatabaseThreadStore(db_factory, user_id),
    )


def build_workflow(dependencies: WorkflowDependencies, checkpointer: Any):
    def run_node(name: str):
        def execute(state: AgentState, config: RunnableConfig):
            resolved = config.get("configurable", {}).get("ai_model_run")
            if resolved is None:
                raise ValueError("Jalankan graph melalui WorkflowSession agar pilihan model dibekukan per run.")
            llm = dependencies.llm.for_node(name, resolved) if name in LLM_NODES else None
            nodes = AgentNodes(llm, dependencies.accounts, dependencies.journals, dependencies.store)
            result = getattr(nodes, name)(state)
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
        {"parse_and_clarify": "parse_and_clarify", "lookup_and_classify_accounts": "lookup_and_classify_accounts", "end": END},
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

    def __init__(self, graph: Any, store: ThreadStore, catalog: ModelCatalog | None = None, *, serialize: bool = True):
        self.graph = graph
        self.store = store
        self.catalog = catalog
        self.serialize = serialize

    @staticmethod
    def _config(thread_id: str) -> dict:
        return {"configurable": {"thread_id": thread_id}}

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
            return self.graph.invoke(initial, config)

    def resume(self, thread_id: str, payload: ResumeAction | dict, *, model_key: str | None = None):
        action = ResumeAction.model_validate(payload)
        config = self._run_config(thread_id, model_key) if action.action == "clarify" else self._config(thread_id)
        with self._lock(thread_id):
            self.store.verify_owner(thread_id)
            snapshot = self.graph.get_state(config)
            if action.action != "clarify":
                # Review/edit/save/cancel do not need provider credentials.
                resolved = snapshot.values.get("model_selection")
                if resolved is None:
                    resolved = self._run_config(thread_id, model_key)["configurable"]["ai_model_run"]
                config["configurable"]["ai_model_run"] = resolved
            if not snapshot.next:
                raise ValueError("Sesi tidak sedang menunggu aksi.")
            if any(task.error for task in snapshot.tasks):
                raise ValueError("Panggilan sebelumnya gagal; gunakan retry pada thread_id yang sama.")
            if snapshot.values.get("thread_id") != thread_id:
                raise ValueError("thread_id checkpoint tidak cocok.")
            if action.proposal_version != snapshot.values.get("proposal_version", 0):
                raise ValueError("Versi usulan sudah berubah.")
            waiting_node = snapshot.next[0]
            if waiting_node == "input_domain_guard":
                if action.action not in {"clarify", "cancel"} or action.transaction_id:
                    raise ValueError("Sesi menunggu klarifikasi tingkat sesi.")
            elif waiting_node in {"parse_and_clarify", "human_review"}:
                if action.action in {"clarify", "edit"} and not any(
                    item["transaction_id"] == action.transaction_id
                    for item in snapshot.values.get("transactions", [])
                ) and not (waiting_node == "parse_and_clarify" and not snapshot.values.get("transactions")
                           and action.action == "clarify" and action.transaction_id is None):
                    raise ValueError("transaction_id tidak dikenal.")
                if waiting_node == "parse_and_clarify" and action.action not in {"clarify", "cancel"}:
                    raise ValueError("Sesi menunggu klarifikasi transaksi.")
                if action.action == "approve" and not (
                    snapshot.values.get("transactions")
                    and all(
                        item["status"] == "VALID" and item["proposal"]
                        for item in snapshot.values["transactions"]
                    )
                    and self.store.can_approve()
                ):
                    raise ValueError("Batch belum valid atau pengguna tidak berhak menyetujui.")
            self.store.verify_action(thread_id, action.proposal_version, action.action)
            return self.graph.invoke(Command(resume=action.model_dump(mode="json")), config)

    def retry(self, thread_id: str, *, model_key: str | None = None):
        """Retry an errored task with the last committed checkpoint, without a new action."""
        config = self._run_config(thread_id, model_key)
        with self._lock(thread_id):
            self.store.verify_owner(thread_id)
            snapshot = self.graph.get_state(config)
            if not snapshot.next or not any(task.error for task in snapshot.tasks):
                raise ValueError("Sesi tidak memiliki panggilan gagal untuk dicoba ulang.")
            return self.graph.invoke(None, config)

    def state(self, thread_id: str) -> AgentState:
        self.store.verify_owner(thread_id)
        config = self._config(thread_id)
        values = self.graph.get_state(config).values
        return values
