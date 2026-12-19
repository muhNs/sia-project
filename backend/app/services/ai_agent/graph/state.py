from typing import Any, TypedDict

class AgentState(TypedDict, total=False):
    thread_id: str
    input_text: str
    messages: list[dict[str, str]]
    transactions: list[dict[str, Any]]
    target_transaction_id: str | None
    pending_review_text: str | None
    pending_instruction: dict[str, Any] | None
    review_batch: dict[str, Any] | None
    review_commit_version: int | None
    affected_transaction_ids: list[str]
    review_target_id: str | None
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


def active_transactions(items: list[dict]) -> list[dict]:
    return [item for item in items if item["status"] != "CANCELLED"]


def ready_for_approval(active: list[dict]) -> bool:
    return bool(active) and all(item["status"] == "VALID" and item.get("proposal") for item in active)


def review_status(items: list[dict]) -> str:
    active = active_transactions(items)
    if ready_for_approval(active):
        return "READY_FOR_REVIEW"
    if any(item["status"] == "NEEDS_CLARIFICATION" for item in active):
        return "NEEDS_CLARIFICATION"
    return "NEEDS_CORRECTION"
