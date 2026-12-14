"""Thin adapters to the existing CoA and Journal services."""

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from hashlib import sha256
import json
from typing import Protocol

from sqlalchemy import select, text
from sqlalchemy.orm import Session
from langchain_core.tools import StructuredTool

from app.database.models.ai_agent_thread import AIAgentThread
from app.database.models.enums import AccountStatus, JournalSource, UserRole
from app.database.models.user import User
from app.core.config import get_settings
from app.services.ai_agent.schemas import AccountCandidate, AccountSearchInput, SavedJournal
from app.services.coa import service as coa_service
from app.services.coa.schemas import AccountListQuery
from app.services.journals import service as journal_service
from app.services.journals.schemas import CreateJournalBatchRequest, JournalDraftPayload


class SessionConflictError(ValueError):
    """Action does not match the owned, current thread."""


class AccountLookup(Protocol):
    def search_active_accounts(self, query: str) -> list[AccountCandidate]: ...


def account_search_tool(lookup: AccountLookup, roles: dict[str, str], categories: dict[str, str], candidates: dict) -> StructuredTool:
    def search_active_accounts(role: str, query: str) -> str:
        if role not in roles:
            raise ValueError("Role pencarian akun tidak dikenal.")
        rows = [AccountCandidate.model_validate(row) for row in lookup.search_active_accounts(query)]
        found = [row.model_dump(mode="json") for row in rows if row.category == categories[role]]
        previous = {row["code"]: row for row in candidates.get(role, [])}
        previous.update({row["code"]: row for row in found})
        candidates[role] = list(previous.values())
        return json.dumps({"role": role, "query": query, "accounts": found}, ensure_ascii=False)

    return StructuredTool.from_function(
        search_active_accounts, name="search_active_accounts",
        description="Cari akun CoA aktif untuk role transaksi; hanya hasil role ini yang boleh dipilih.",
        args_schema=AccountSearchInput,
    )


class JournalValidator(Protocol):
    def validate_journal_proposal(self, proposal: JournalDraftPayload) -> None: ...


class ThreadStore(Protocol):
    def exclusive(self, thread_id: str, timeout: int = 10) -> AbstractContextManager[None]: ...

    def ensure(self, thread_id: str, title: str) -> None: ...

    def sync(self, thread_id: str, status: str, version: int) -> None: ...

    def verify_action(self, thread_id: str, version: int, action: str | None = None) -> None: ...

    def verify_owner(self, thread_id: str) -> None: ...

    def can_approve(self) -> bool: ...

    def save(
        self, thread_id: str, version: int, transaction_ids: list[str],
        proposals: list[JournalDraftPayload],
    ) -> dict[str, dict[str, int | str]]: ...


@dataclass
class DatabaseAccountLookup:
    db_factory: Callable[[], Session]

    def search_active_accounts(self, query: str) -> list[AccountCandidate]:
        with self.db_factory() as db:
            try:
                account = coa_service.get_account_by_id(db, query)
            except coa_service.AccountNotFoundError:
                account = None
            if account is not None and account.status == AccountStatus.ACTIVE:
                rows = [account]
            else:
                rows, _ = coa_service.get_all_account(
                    db, AccountListQuery(search=query, status=AccountStatus.ACTIVE, page_size=100)
                )
            return [
                AccountCandidate(
                    code=row.kode_akun,
                    name=row.nama_akun,
                    category=row.kategori_akun.value,
                )
                for row in rows
            ]


@dataclass
class DatabaseJournalValidator:
    db_factory: Callable[[], Session]

    def validate_journal_proposal(self, proposal: JournalDraftPayload) -> None:
        with self.db_factory() as db:
            journal_service.validate_journal_proposal(db, proposal)
            db.rollback()


@dataclass
class DatabaseThreadStore:
    db_factory: Callable[[], Session]
    user_id: int

    def _owned(self, db: Session, thread_id: str, *, lock: bool = False) -> AIAgentThread:
        statement = select(AIAgentThread).where(AIAgentThread.id == thread_id)
        if lock:
            statement = statement.with_for_update()
        row = db.scalar(statement)
        if row is None or row.user_id != self.user_id:
            raise SessionConflictError("Sesi tidak ditemukan atau bukan milik pengguna.")
        return row

    def ensure(self, thread_id: str, title: str) -> None:
        with self.db_factory() as db:
            row = db.get(AIAgentThread, thread_id)
            if row is None:
                db.add(AIAgentThread(
                    id=thread_id, user_id=self.user_id, title=title[:150],
                    status="PROCESSING", proposal_version=0,
                ))
                db.commit()
            elif row.user_id != self.user_id:
                raise SessionConflictError("Sesi tidak ditemukan atau bukan milik pengguna.")

    @contextmanager
    def exclusive(self, thread_id: str, timeout: int = 10) -> Iterator[None]:
        raw = f"{get_settings().db_name}:{thread_id}"
        lock_name = "ai-agent:" + sha256(raw.encode()).hexdigest()[:50]
        with self.db_factory() as db:
            acquired = db.scalar(text("SELECT GET_LOCK(:name, :timeout)"), {"name": lock_name, "timeout": timeout})
            if acquired != 1:
                raise SessionConflictError("Sesi sedang diproses; coba lagi.")
            try:
                yield
            finally:
                db.scalar(text("SELECT RELEASE_LOCK(:name)"), {"name": lock_name})

    def verify_owner(self, thread_id: str) -> None:
        with self.db_factory() as db:
            self._owned(db, thread_id)

    def sync(self, thread_id: str, status: str, version: int) -> None:
        with self.db_factory() as db:
            row = self._owned(db, thread_id, lock=True)
            if row.status == "DRAFT_SAVED":
                return
            if version < row.proposal_version:
                raise SessionConflictError("Versi sesi di database lebih baru.")
            row.status = status
            row.proposal_version = version
            db.commit()

    def verify_action(self, thread_id: str, version: int, action: str | None = None) -> None:
        with self.db_factory() as db:
            row = self._owned(db, thread_id)
            if row.proposal_version != version or row.status == "CANCELLED" or (
                row.status == "DRAFT_SAVED" and action != "approve"
            ):
                raise SessionConflictError("Versi usulan sudah berubah atau sesi telah selesai.")

    def can_approve(self) -> bool:
        with self.db_factory() as db:
            actor = db.get(User, self.user_id)
            return bool(actor and actor.status and actor.role in {UserRole.ADMIN, UserRole.ACCOUNTANT})

    def save(
        self, thread_id: str, version: int, transaction_ids: list[str],
        proposals: list[JournalDraftPayload],
    ) -> dict[str, dict[str, int | str]]:
        with self.db_factory() as db:
            try:
                row = self._owned(db, thread_id, lock=True)
                if row.status == "DRAFT_SAVED" and row.saved_journals:
                    return row.saved_journals
                if row.proposal_version != version:
                    raise SessionConflictError("Versi usulan sudah berubah.")
                actor = db.get(User, self.user_id)
                if actor is None or not actor.status or actor.role not in {UserRole.ADMIN, UserRole.ACCOUNTANT}:
                    raise SessionConflictError("Pengguna tidak berhak menyimpan jurnal.")
                for index, proposal in enumerate(proposals, 1):
                    try:
                        journal_service.validate_journal_proposal(db, proposal)
                    except journal_service.JournalValidationError as exc:
                        raise journal_service.JournalValidationError(f"Jurnal {index}: {exc}") from exc
                request = CreateJournalBatchRequest(
                    journals=proposals, source=JournalSource.AI_AGENT,
                    proposal_id=thread_id, proposal_version=version,
                )
                result = journal_service.create_journal_batch(
                    db, request, actor, f"ai-agent:{thread_id}:{version}", commit=False,
                )
                saved = {
                    transaction_id: SavedJournal(
                        journal_id=journal_id, transaction_code=code,
                    ).model_dump()
                    for transaction_id, journal_id, code in zip(
                        transaction_ids, result.journal_ids, result.transaction_codes, strict=True
                    )
                }
                row.saved_journals = saved
                row.status = "DRAFT_SAVED"
                db.commit()
                return saved
            except Exception:
                db.rollback()
                raise
