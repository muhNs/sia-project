"""Serializable contracts for the AI Agent workflow."""

from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
import re
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.services.journals.schemas import JournalDraftPayload, JournalLineInput


class AgentModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class StartInput(AgentModel):
    thread_id: UUID
    text: str = Field(min_length=1)


class TransactionFacts(AgentModel):
    transaction_date: date | None = None
    amount: str | None = None
    cash_amount: str | None = None
    payment: Literal["CASH", "BANK", "PAYABLE"] | None = None
    bank_name: str | None = None
    payment_date: date | None = None
    salary_period: str | None = Field(default=None, max_length=80)
    prior_recognized: bool | None = None
    repayment_required: bool | None = None
    source_account: str | None = Field(default=None, max_length=120)
    destination_account: str | None = Field(default=None, max_length=120)

    @model_validator(mode="before")
    @classmethod
    def legacy_checkpoint(cls, value: Any) -> Any:
        if isinstance(value, dict):
            return {key: item for key, item in value.items()
                    if key not in {"kind", "template_kind", "event_label"}}
        return value

    @field_validator("amount", "cash_amount")
    @classmethod
    def valid_amount(cls, value: str | None) -> str | None:
        if value is None:
            return None
        raw = str(value).strip().lower().replace("rp", "").strip()
        multiplier = Decimal(1000000) if raw.endswith("juta") else Decimal(1)
        raw = raw.removesuffix("juta").strip().replace(" ", "")
        if multiplier != 1:
            raw = raw.replace(",", ".")
        elif re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", raw):
            raw = raw.replace(".", "").replace(",", "")
        elif "," in raw and "." in raw:
            raise ValueError("Format nominal ambigu; minta konfirmasi.")
        elif "," in raw:
            raw = raw.replace(",", ".")
        try:
            normalized = format(Decimal(raw) * multiplier, ".2f")
        except InvalidOperation as exc:
            raise ValueError("Nominal tidak valid atau ambigu; minta konfirmasi.") from exc
        return JournalLineInput.validate_amount(normalized)


class AccountRole(AgentModel):
    role_id: str = Field(min_length=1, max_length=80)
    purpose: str = Field(min_length=1, max_length=200)
    category: Literal["ASSET", "LIABILITY", "EQUITY", "REVENUE", "EXPENSE"]


class ParsedTransaction(AgentModel):
    description: str
    facts: TransactionFacts
    status: Literal["PARSED", "NEEDS_CLARIFICATION"] = "PARSED"
    account_roles: list[AccountRole] = Field(default_factory=list)
    question: str | None = None

    @model_validator(mode="after")
    def unique_roles(self) -> "ParsedTransaction":
        ids = [role.role_id for role in self.account_roles]
        if len(ids) != len(set(ids)):
            raise ValueError("role_id harus unik dalam transaksi.")
        return self


class ParsedBatch(AgentModel):
    status: Literal["IN_SCOPE", "NEEDS_CLARIFICATION", "OUT_OF_SCOPE"] = "IN_SCOPE"
    response: str | None = None
    transactions: list[ParsedTransaction] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def valid_batch(self) -> "ParsedBatch":
        if self.status == "IN_SCOPE" and not self.transactions:
            raise ValueError("Transaksi kosong.")
        return self


class ProposedLine(AgentModel):
    role_id: str
    account_code: str
    side: Literal["DEBIT", "CREDIT"]
    amount_source: Literal["total", "paid", "remainder"]


class JournalPlan(AgentModel):
    lines: list[ProposedLine] = Field(default_factory=list)
    clarification: str | None = None
    reasoning: str | None = None


class AccountSelection(AgentModel):
    role: str
    code: str | None


class AccountChoices(AgentModel):
    selections: list[AccountSelection]
    clarification: str | None = None


class AccountSearchInput(AgentModel):
    role: str = Field(min_length=1)
    query: str = Field(min_length=1, max_length=100)


class AccountCandidate(AgentModel):
    code: str
    name: str
    category: str


class ValidationIssue(AgentModel):
    transaction_id: str
    message: str
    line_index: int | None = None


class SavedJournal(AgentModel):
    journal_id: int
    transaction_code: str


class ResumeAction(AgentModel):
    action: Literal["clarify", "edit", "approve", "cancel"]
    proposal_version: int = Field(ge=0)
    transaction_id: str | None = None
    answer: str | None = None
    proposal: JournalDraftPayload | None = None

    @model_validator(mode="after")
    def valid_payload(self) -> "ResumeAction":
        if self.action == "clarify" and not self.answer:
            raise ValueError("Jawaban klarifikasi wajib diisi.")
        if self.action == "edit" and (not self.transaction_id or not self.proposal):
            raise ValueError("Edit memerlukan transaction_id dan proposal.")
        if self.action in {"approve", "cancel"} and (
            self.transaction_id or self.answer or self.proposal
        ):
            raise ValueError("Aksi batch tidak menerima target atau isi transaksi.")
        return self


class ReviewSnapshot(AgentModel):
    thread_id: str
    proposal_version: int
    status: str
    can_approve: bool
    transactions: list[dict]
    messages: list[dict]


class DomainDecision(AgentModel):
    outcome: Literal["IN_SCOPE", "AMBIGUOUS", "OUT_OF_SCOPE"]
    response: str | None = None


# HTTP contracts use snake_case, matching the graph and the stage 3 PRD.
class CreateThreadRequest(AgentModel):
    message: str = Field(min_length=1, max_length=20000)
    model_key: str | None = Field(default=None, min_length=1, max_length=64)


class ThreadListQuery(AgentModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=10, ge=1, le=100)


class UpdateThreadModelRequest(AgentModel):
    model_key: str = Field(min_length=1, max_length=64)


class ClarifyAction(AgentModel):
    action: Literal["clarify"]
    proposal_version: int = Field(ge=0)
    transaction_id: str | None = Field(default=None, min_length=1)
    answer: str = Field(min_length=1, max_length=20000)


class JournalChanges(AgentModel):
    description: str | None = Field(default=None, min_length=1, max_length=2000)
    transaction_date: date | None = None
    lines: list[JournalLineInput] | None = Field(default=None, min_length=2, max_length=200)

    @model_validator(mode="after")
    def nonempty_changes(self) -> "JournalChanges":
        if not self.model_fields_set or any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Isi minimal satu perubahan; nilai null tidak diperbolehkan.")
        return self


class EditAction(AgentModel):
    action: Literal["edit"]
    proposal_version: int = Field(ge=0)
    transaction_id: str = Field(min_length=1)
    changes: JournalChanges


class ApproveAction(AgentModel):
    action: Literal["approve"]
    proposal_version: int = Field(ge=0)


class CancelAction(AgentModel):
    action: Literal["cancel"]
    proposal_version: int = Field(ge=0)


AgentAction = Annotated[ClarifyAction | EditAction | ApproveAction | CancelAction, Field(discriminator="action")]


class ModelOption(AgentModel):
    model_key: str
    label: str
    kind: Literal["single", "combination"]


class ModelCatalogResponse(AgentModel):
    items: list[ModelOption]
    default_model_key: str | None


class TimestampResponse(AgentModel):
    @field_validator("created_at", "updated_at", check_fields=False)
    @classmethod
    def utc_timestamp(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class ThreadModelResponse(TimestampResponse):
    thread_id: str
    model_key: str
    updated_at: datetime


class ThreadSummary(TimestampResponse):
    thread_id: str
    title: str
    status: str
    model_key: str | None
    created_at: datetime
    updated_at: datetime
    proposal_version: int
    can_approve: bool = False


class ThreadPage(AgentModel):
    items: list[ThreadSummary]
    page: int
    page_size: int
    total: int


class AgentMessage(AgentModel):
    role: Literal["user", "assistant", "system"]
    content: str


class JournalLineResponse(AgentModel):
    account_code: str
    account_name: str | None
    debit: str
    credit: str


class TransactionSnapshot(AgentModel):
    transaction_id: str
    description: str
    transaction_date: date | None
    status: str
    lines: list[JournalLineResponse]
    total_debit: str | None
    total_credit: str | None
    questions: list[str]
    issues: list[ValidationIssue]
    edit_issues: list[ValidationIssue]
    candidates: dict[str, list[AccountCandidate]]
    facts: TransactionFacts
    account_roles: list[AccountRole] = Field(default_factory=list)
    reference_ids: list[str] = Field(default_factory=list)
    reasoning: str | None = None
    llm_origins: list[dict[str, str]]


class SavedJournalResult(SavedJournal):
    transaction_id: str


class ThreadSnapshot(ThreadSummary):
    messages: list[AgentMessage]
    transactions: list[TransactionSnapshot]
    saved_journals: list[SavedJournalResult]
    domain_question: str | None = None
    closure_reason: str | None = None
    waiting_for: str | None = None
    can_retry: bool = False
    model_usage: list[dict[str, str]] = Field(default_factory=list)


class AgentErrorResponse(AgentModel):
    # Native auth/request errors retain the same detail shape as other modules.
    detail: str | list[dict[str, Any]]
    code: str | None = None
    thread_id: str | None = None
    issues: list[ValidationIssue] = Field(default_factory=list)
    snapshot: ThreadSnapshot | None = None
