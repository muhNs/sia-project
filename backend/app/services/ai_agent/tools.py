"""Thin adapters to the existing CoA and Journal services."""

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from hashlib import sha256
import json
from typing import Protocol

from sqlalchemy import select, text
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from langchain_core.tools import StructuredTool

from app.database.models.ai_agent_thread import AIAgentThread
from app.database.models.branch import Branch
from app.database.models.enums import AccountCategory, JournalSource
from app.middleware.branch_scope import verify_accountant
from app.services.ai_agent.schemas import AccountCandidate, AccountSearchInput, SavedJournal
from app.services.coa import service as coa_service
from app.services.journals import service as journal_service
from app.services.journals.schemas import CreateJournalBatchRequest, JournalDraftPayload


class SessionConflictError(ValueError):
    """Action does not match the owned, current thread."""


class AccountLookup(Protocol):
    def search_active_accounts(self, query: str) -> list[AccountCandidate]: ...

    def search_role_accounts(self, query: str, category: str) -> list[AccountCandidate]:
        return [row for row in self.search_active_accounts(query) if row.category == category]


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
    user_id: int
    branch_id: int

    def search_active_accounts(self, query: str, category: AccountCategory | None = None) -> list[AccountCandidate]:
        with self.db_factory() as db:
            verify_accountant(db, self.user_id, self.branch_id)
            branch = db.get(Branch, self.branch_id)
            rows = coa_service.search_active_accounts(db, branch, query, category)
            return [
                AccountCandidate(
                    code=row.kode_akun,
                    name=row.nama_akun,
                    category=row.kategori_akun.value,
                    report_group=row.report_group,
                )
                for row in rows
            ]

    def search_role_accounts(self, query: str, category: str) -> list[AccountCandidate]:
        return self.search_active_accounts(query, AccountCategory(category))


@dataclass
class DatabaseJournalValidator:
    db_factory: Callable[[], Session]
    user_id: int
    branch_id: int

    def validate_journal_proposal(self, proposal: JournalDraftPayload) -> None:
        with self.db_factory() as db:
            verify_accountant(db, self.user_id, self.branch_id)
            journal_service.validate_journal_proposal(db, proposal, self.branch_id)
            db.rollback()


@dataclass
class DatabaseThreadStore:
    db_factory: Callable[[], Session]
    user_id: int
    branch_id: int

    def _owned(self, db: Session, thread_id: str, *, lock: bool = False) -> AIAgentThread:
        statement = select(AIAgentThread).where(
            AIAgentThread.id == thread_id, AIAgentThread.user_id == self.user_id,
            AIAgentThread.branch_id == self.branch_id,
        )
        if lock:
            statement = statement.with_for_update().execution_options(populate_existing=True)
        row = db.scalar(statement)
        if row is None:
            raise SessionConflictError("Sesi tidak ditemukan atau bukan milik pengguna.")
        return row

    def ensure(self, thread_id: str, title: str) -> None:
        with self.db_factory() as db:
            verify_accountant(db, self.user_id, self.branch_id, lock=True)
            row = db.scalar(select(AIAgentThread.id).where(
                AIAgentThread.id == thread_id, AIAgentThread.user_id == self.user_id,
                AIAgentThread.branch_id == self.branch_id,
            ).with_for_update())
            if row is None:
                db.add(AIAgentThread(
                    id=thread_id, user_id=self.user_id, branch_id=self.branch_id, title=title[:150],
                    status="PROCESSING", proposal_version=0,
                ))
                try:
                    db.commit()
                except IntegrityError as exc:
                    db.rollback()
                    if exc.orig.args[0] == 1062 or "UNIQUE constraint failed" in str(exc.orig):
                        raise SessionConflictError("Sesi tidak ditemukan atau bukan milik pengguna.") from exc
                    raise

    @contextmanager
    def exclusive(self, thread_id: str, timeout: int = 10) -> Iterator[None]:
        with self.db_factory() as db:
            raw = f"{db.get_bind().url.database}:{self.branch_id}:{thread_id}"
            lock_name = "ai-agent:" + sha256(raw.encode()).hexdigest()[:50]
            acquired = db.scalar(text("SELECT GET_LOCK(:name, :timeout)"), {"name": lock_name, "timeout": timeout})
            if acquired != 1:
                raise SessionConflictError("Sesi sedang diproses; coba lagi.")
            try:
                yield
            finally:
                db.scalar(text("SELECT RELEASE_LOCK(:name)"), {"name": lock_name})

    def verify_owner(self, thread_id: str) -> None:
        with self.db_factory() as db:
            verify_accountant(db, self.user_id, self.branch_id)
            self._owned(db, thread_id)

    def sync(self, thread_id: str, status: str, version: int) -> None:
        with self.db_factory() as db:
            verify_accountant(db, self.user_id, self.branch_id, lock=True)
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
            verify_accountant(db, self.user_id, self.branch_id)
            row = self._owned(db, thread_id)
            if row.proposal_version != version or row.status == "CANCELLED" or (
                row.status == "DRAFT_SAVED" and action != "approve"
            ):
                raise SessionConflictError("Versi usulan sudah berubah atau sesi telah selesai.")

    def can_approve(self) -> bool:
        with self.db_factory() as db:
            try:
                verify_accountant(db, self.user_id, self.branch_id)
            except HTTPException:
                return False
            return True

    def save(
        self, thread_id: str, version: int, transaction_ids: list[str],
        proposals: list[JournalDraftPayload],
    ) -> dict[str, dict[str, int | str]]:
        with self.db_factory() as db:
            try:
                actor = verify_accountant(db, self.user_id, self.branch_id, lock=True)
                row = self._owned(db, thread_id, lock=True)
                if row.status == "DRAFT_SAVED" and row.saved_journals:
                    return row.saved_journals
                if row.status != "READY_FOR_REVIEW":
                    raise SessionConflictError("Sesi tidak siap menyimpan usulan jurnal.")
                if row.proposal_version != version:
                    raise SessionConflictError("Versi usulan sudah berubah.")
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
