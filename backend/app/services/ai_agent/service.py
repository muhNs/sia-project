"""Owned HTTP sessions around the existing persistent accounting workflow."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import PROJECT_ROOT, Settings
from app.database.models.account import Account
from app.database.models.ai_agent_thread import AIAgentThread
from app.database.models.enums import UserRole
from app.database.models.user import User
from app.services.ai_agent.graph.checkpointer import open_sqlite_checkpointer
from app.services.ai_agent.graph.workflow import WorkflowDependencies, WorkflowSession, build_workflow, database_dependencies
from app.services.ai_agent.llm import AgentLLMError, LLMAdapter, ModelCatalog, ModelUnavailableError
from app.services.ai_agent.schemas import (
    AgentAction, ApproveAction, CancelAction, ClarifyAction, CreateThreadRequest, EditAction,
    ModelCatalogResponse, ModelOption, ResumeAction, ThreadListQuery, ThreadModelResponse,
    ThreadPage, ThreadSnapshot, ThreadSummary, TransactionSnapshot, ValidationIssue,
)
from app.services.ai_agent.tools import SessionConflictError
from app.services.journals import service as journal_service
from app.services.journals.schemas import JournalDraftPayload


def owned_threads(user_id: int):
    """Scope thread reads to the owner, including reads by administrators."""
    return select(AIAgentThread).where(AIAgentThread.user_id == user_id)


class AgentServiceError(Exception):
    def __init__(self, status: int, detail: str, code: str, *, thread_id: str | None = None,
                 issues: list[ValidationIssue] | None = None, snapshot: ThreadSnapshot | None = None):
        super().__init__(detail)
        self.status = status
        self.detail = detail
        self.code = code
        self.thread_id = thread_id
        self.issues = issues or []
        self.snapshot = snapshot


class AIAgentService:
    def __init__(self, db_factory: Callable[[], Session], user_id: int, settings: Settings,
                 *, dependencies: WorkflowDependencies | None = None):
        self.db_factory = db_factory
        self.user_id = user_id
        self.settings = settings
        self.catalog = ModelCatalog(settings)
        self.dependencies = dependencies or database_dependencies(db_factory, user_id, LLMAdapter(settings))
        path = settings.ai_agent_checkpoint_path
        self.checkpoint_path = path if path.is_absolute() else PROJECT_ROOT / path

    def _row(self, thread_id: str) -> AIAgentThread:
        with self.db_factory() as db:
            row = db.scalar(owned_threads(self.user_id).where(AIAgentThread.id == thread_id))
            if row is None:
                raise AgentServiceError(404, "Sesi tidak ditemukan.", "thread_not_found")
            db.expunge(row)
            return row

    def _allowed(self) -> bool:
        with self.db_factory() as db:
            actor = db.get(User, self.user_id)
            return bool(actor and actor.status and actor.role in {UserRole.ADMIN, UserRole.ACCOUNTANT})

    def _model(self, model_key: str | None, thread_id: str | None = None) -> str:
        selected = model_key or self.settings.ai_default_model_key
        if selected not in self.catalog.models and selected not in self.catalog.combinations:
            raise AgentServiceError(422, "Pilihan model AI tidak terdaftar.", "invalid_model", thread_id=thread_id)
        try:
            self.catalog.resolve(selected)
        except ModelUnavailableError as exc:
            raise AgentServiceError(503, str(exc), "model_unavailable", thread_id=thread_id) from exc
        return selected

    def models(self) -> ModelCatalogResponse:
        items = [ModelOption.model_validate({key: row[key] for key in ("model_key", "label", "kind")})
                 for row in self.catalog.list_options()]
        default = self.settings.ai_default_model_key
        return ModelCatalogResponse(items=items, default_model_key=default if any(
            item.model_key == default for item in items
        ) else None)

    @contextmanager
    def _runtime(self) -> Iterator[WorkflowSession]:
        with open_sqlite_checkpointer(self.checkpoint_path) as saver:
            yield WorkflowSession(build_workflow(self.dependencies, saver), self.dependencies.store,
                                  self.catalog, serialize=False)

    @contextmanager
    def _exclusive(self, thread_id: str, timeout: int = 0) -> Iterator[None]:
        try:
            # Share one MySQL lock across metadata and graph operations; no inner runner lock.
            with self.dependencies.store.exclusive(thread_id, timeout=timeout):
                yield
        except SessionConflictError as exc:
            raise AgentServiceError(409, str(exc), "session_conflict", thread_id=thread_id) from exc

    def create(self, payload: CreateThreadRequest) -> ThreadSnapshot:
        selected = self._model(payload.model_key)
        thread_id = str(uuid4())
        with self._exclusive(thread_id):
            # Commit ownership and selection before any provider request.
            with self.db_factory() as db:
                db.add(AIAgentThread(id=thread_id, user_id=self.user_id, title=payload.message[:150],
                                     model_key=selected, status="PROCESSING", proposal_version=0))
                db.commit()
            with self._runtime() as workflow:
                self._run(thread_id, lambda: workflow.start(
                    {"thread_id": thread_id, "text": payload.message}, model_key=selected,
                ))
                return self._snapshot(self._row(thread_id), workflow)

    def list_threads(self, query: ThreadListQuery) -> ThreadPage:
        with self.db_factory() as db:
            statement = owned_threads(self.user_id)
            total = db.scalar(statement.with_only_columns(func.count(), maintain_column_froms=True)) or 0
            rows = list(db.scalars(statement.order_by(
                AIAgentThread.updated_at.desc(), AIAgentThread.id.desc(),
            ).offset((query.page - 1) * query.page_size).limit(query.page_size)))
            for row in rows:
                db.expunge(row)
        with self._runtime() as workflow:
            items = []
            for row in rows:
                checkpoint = workflow.graph.get_state(workflow._config(row.id))
                items.append(self._summary(row, checkpoint.values, bool(
                    any(task.error for task in checkpoint.tasks)
                )))
        return ThreadPage(items=items, page=query.page, page_size=query.page_size, total=total)

    def get_thread(self, thread_id: str) -> ThreadSnapshot:
        row = self._row(thread_id)
        with self._runtime() as workflow:
            return self._snapshot(row, workflow)

    def update_model(self, thread_id: str, model_key: str) -> ThreadModelResponse:
        self._row(thread_id)
        with self._exclusive(thread_id):
            row = self._row(thread_id)
            if row.status in {"DRAFT_SAVED", "CANCELLED"}:
                raise AgentServiceError(409, "Sesi telah selesai.", "session_finished", thread_id=thread_id)
            with self._runtime() as workflow:
                checkpoint = workflow.graph.get_state(workflow._config(thread_id))
                if not checkpoint.next:
                    raise AgentServiceError(409, "Sesi tidak dapat dilanjutkan.", "invalid_state", thread_id=thread_id)
            selected = self._model(model_key, thread_id)
            with self.db_factory() as db:
                current = db.get(AIAgentThread, thread_id)
                current.model_key = selected
                current.updated_at = datetime.now(UTC).replace(tzinfo=None)
                db.commit()
            updated = self._row(thread_id)
            return ThreadModelResponse(thread_id=thread_id, model_key=selected, updated_at=updated.updated_at)

    def action(self, thread_id: str, payload: AgentAction) -> ThreadSnapshot:
        self._row(thread_id)
        # An identical concurrent approval waits for the first commit, then replays it.
        with self._exclusive(thread_id, timeout=10 if isinstance(payload, ApproveAction) else 0), self._runtime() as workflow:
            row = self._row(thread_id)
            if isinstance(payload, ApproveAction) and row.status == "DRAFT_SAVED" and (
                row.proposal_version == payload.proposal_version and row.saved_journals
            ):
                if not self._allowed():
                    raise AgentServiceError(403, "Pengguna tidak berhak menyimpan jurnal.", "forbidden", thread_id=thread_id)
                return self._snapshot(row, workflow)
            self._active_version(row, payload.proposal_version)
            checkpoint = workflow.graph.get_state(workflow._config(thread_id))
            if any(task.error for task in checkpoint.tasks):
                raise AgentServiceError(409, "Proses sebelumnya gagal; gunakan actions?retry=true tanpa body.",
                                        "retry_required", thread_id=thread_id)
            if not checkpoint.next:
                raise AgentServiceError(409, "Sesi tidak sedang menunggu aksi.", "invalid_state", thread_id=thread_id)
            state = checkpoint.values
            if state.get("proposal_version", 0) != payload.proposal_version:
                raise AgentServiceError(409, "Versi checkpoint belum sesuai.", "stale_version", thread_id=thread_id)
            waiting = checkpoint.next[0]
            if isinstance(payload, ApproveAction):
                if not self._allowed():
                    raise AgentServiceError(403, "Pengguna tidak berhak menyimpan jurnal.", "forbidden", thread_id=thread_id)
                if waiting != "human_review" or not self._can_approve(row, state):
                    raise AgentServiceError(409, "Seluruh transaksi harus valid sebelum disetujui.",
                                            "batch_not_ready", thread_id=thread_id)
            if (waiting == "input_domain_guard" or waiting == "parse_and_clarify" and not state.get("transactions")) and not (isinstance(payload, CancelAction) or isinstance(payload, ClarifyAction) and payload.transaction_id is None):
                raise AgentServiceError(409, "Sesi menunggu klarifikasi tingkat sesi.", "invalid_action", thread_id=thread_id)
            if waiting == "parse_and_clarify" and not isinstance(payload, (ClarifyAction, CancelAction)):
                raise AgentServiceError(409, "Sesi menunggu klarifikasi transaksi.", "invalid_action", thread_id=thread_id)
            action_data = payload.model_dump(mode="json")
            if isinstance(payload, (ClarifyAction, EditAction)) and waiting != "input_domain_guard" and state.get("transactions"):
                target = next((item for item in state.get("transactions", [])
                               if item["transaction_id"] == payload.transaction_id), None)
                if target is None:
                    raise AgentServiceError(422, "transaction_id tidak dikenal.", "invalid_transaction", thread_id=thread_id)
                if isinstance(payload, EditAction):
                    base = target.get("proposal") or target.get("last_valid_proposal")
                    if base is None:
                        base = {"description": target["description"],
                                "transaction_date": target["facts"]["transaction_date"], "lines": []}
                    try:
                        proposal = JournalDraftPayload.model_validate({
                            **base, **payload.changes.model_dump(mode="json", exclude_unset=True),
                        })
                    except ValidationError as exc:
                        raise AgentServiceError(422, "Koreksi jurnal belum lengkap.", "invalid_edit", thread_id=thread_id) from exc
                    action_data.pop("changes")
                    action_data["proposal"] = proposal.model_dump(mode="json")
            selected = self._model(row.model_key, thread_id) if isinstance(payload, ClarifyAction) else row.model_key
            action = ResumeAction.model_validate(action_data)
            self._run(thread_id, lambda: workflow.resume(thread_id, action, model_key=selected))
            result = self._snapshot(self._row(thread_id), workflow)
            if isinstance(payload, EditAction):
                issues = [issue for item in result.transactions if item.transaction_id == payload.transaction_id
                          for issue in item.edit_issues]
                if issues:
                    raise AgentServiceError(422, "Koreksi jurnal gagal divalidasi.", "invalid_edit", thread_id=thread_id,
                                            issues=issues, snapshot=result)
            return result

    def retry(self, thread_id: str) -> ThreadSnapshot:
        self._row(thread_id)
        with self._exclusive(thread_id), self._runtime() as workflow:
            row = self._row(thread_id)
            if row.status in {"DRAFT_SAVED", "CANCELLED"}:
                raise AgentServiceError(409, "Sesi telah selesai.", "session_finished", thread_id=thread_id)
            selected = self._model(row.model_key, thread_id)
            self._run(thread_id, lambda: workflow.retry(thread_id, model_key=selected))
            return self._snapshot(self._row(thread_id), workflow)

    @staticmethod
    def _active_version(row: AIAgentThread, version: int) -> None:
        if row.status in {"DRAFT_SAVED", "CANCELLED"}:
            raise AgentServiceError(409, "Sesi telah selesai.", "session_finished", thread_id=row.id)
        if row.proposal_version != version:
            raise AgentServiceError(409, "Versi usulan sudah berubah.", "stale_version", thread_id=row.id)

    @staticmethod
    def _run(thread_id: str, operation: Callable[[], Any]) -> None:
        try:
            operation()
        except AgentLLMError as exc:
            raise AgentServiceError(exc.http_status, str(exc), exc.code, thread_id=thread_id) from exc
        except ModelUnavailableError as exc:
            raise AgentServiceError(503, str(exc), "model_unavailable", thread_id=thread_id) from exc
        except journal_service.JournalAccessError as exc:
            raise AgentServiceError(403, str(exc), "forbidden", thread_id=thread_id) from exc
        except journal_service.JournalConflictError as exc:
            raise AgentServiceError(409, str(exc), "journal_conflict", thread_id=thread_id) from exc
        except (ValidationError, journal_service.JournalValidationError) as exc:
            raise AgentServiceError(422, "Data jurnal tidak valid.", "invalid_journal", thread_id=thread_id) from exc
        except ValueError as exc:
            raise AgentServiceError(409, str(exc), "session_conflict", thread_id=thread_id) from exc

    def _can_approve(self, row: AIAgentThread, state: dict, failed: bool = False) -> bool:
        items = state.get("transactions", [])
        return bool(not failed and row.status == "READY_FOR_REVIEW" and row.proposal_version == state.get("proposal_version")
                    and items and all(item["status"] == "VALID" and item.get("proposal") for item in items)
                    and self._allowed())

    def _summary(self, row: AIAgentThread, state: dict, failed: bool = False) -> ThreadSummary:
        return ThreadSummary(thread_id=row.id, title=row.title, status=row.status,
                             model_key=row.model_key or self.models().default_model_key,
                             created_at=row.created_at, updated_at=row.updated_at,
                             proposal_version=row.proposal_version, can_approve=self._can_approve(row, state, failed))

    def _snapshot(self, row: AIAgentThread, workflow: WorkflowSession) -> ThreadSnapshot:
        checkpoint = workflow.graph.get_state(workflow._config(row.id))
        state = checkpoint.values
        failed = any(task.error for task in checkpoint.tasks)
        codes = {line["account_code"] for item in state.get("transactions", [])
                 for line in (item.get("proposal") or item.get("last_valid_proposal") or {}).get("lines", [])}
        with self.db_factory() as db:
            names = dict(db.execute(select(Account.kode_akun, Account.nama_akun).where(Account.kode_akun.in_(codes))).all()) if codes else {}
        transactions = []
        for item in state.get("transactions", []):
            proposal = item.get("proposal") or item.get("last_valid_proposal")
            lines = [{"account_code": line["account_code"], "account_name": names.get(line["account_code"]),
                      "debit": format(Decimal(line["debit"]), ".2f"), "credit": format(Decimal(line["credit"]), ".2f")}
                     for line in proposal["lines"]] if proposal else []
            transactions.append(TransactionSnapshot(
                transaction_id=item["transaction_id"], description=proposal["description"] if proposal else item["description"],
                transaction_date=proposal["transaction_date"] if proposal else item["facts"].get("transaction_date"),
                status=item["status"], lines=lines,
                total_debit=format(sum((Decimal(line["debit"]) for line in lines), Decimal(0)), ".2f") if proposal else None,
                total_credit=format(sum((Decimal(line["credit"]) for line in lines), Decimal(0)), ".2f") if proposal else None,
                questions=[issue["message"] for issue in item.get("issues", [])] if item["status"] == "NEEDS_CLARIFICATION" else [],
                issues=item.get("issues", []), edit_issues=item.get("edit_issues", []),
                candidates=item.get("candidates", {}), facts=item["facts"],
                account_roles=item.get("account_roles", []),
                reference_ids=[str(ref["reference_id"]) for ref in item.get("references", [])],
                reasoning=item.get("reasoning"), llm_origins=item.get("llm_origins", []),
            ))
        # MySQL is authoritative after commit, even if the graph checkpoint lags.
        saved = row.saved_journals or {}
        finished = row.status in {"DRAFT_SAVED", "CANCELLED"}
        return ThreadSnapshot(**self._summary(row, state, failed).model_dump(),
                              messages=state.get("messages") or ([{"role": "user", "content": state["input_text"]}]
                                                               if state.get("input_text") else []), transactions=transactions,
                              saved_journals=[{"transaction_id": key, **value} for key, value in saved.items()],
                              domain_question=state.get("domain_question"), closure_reason=state.get("closure_reason"),
                              waiting_for=checkpoint.next[0] if checkpoint.next and not finished else None,
                              can_retry=bool(failed and not finished), model_usage=state.get("model_usage", []))
