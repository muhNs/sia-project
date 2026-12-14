from typing import Any, TypedDict

class AgentState(TypedDict, total=False):
    thread_id: str
    input_text: str
    messages: list[dict[str, str]]
    transactions: list[dict[str, Any]]
    target_transaction_id: str | None
    proposal_version: int
    status: str
    saved_journals: dict[str, dict[str, Any]] | None
    closure_reason: str | None
    waiting_for_domain: bool
    waiting_for_parse: bool
    domain_question: str | None
    pending_action: dict[str, Any] | None
    route: str | None
    can_approve: bool
    retry_count: int
    revision_pending: bool
    model_selection: dict[str, Any]
    model_usage: list[dict[str, str]]
