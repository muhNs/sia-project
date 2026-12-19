"""Terima request, panggil service jurnal, dan bentuk respons HTTP."""
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import Header, HTTPException, Path, Query, status

from app.middleware.branch_scope import (
    AccountantActor, BranchSelection, CurrentUser, DbSession, resolve_branch,
)
from app.services.journals import service
from app.services.journals.schemas import (
    CreateJournalBatchRequest,
    CreateJournalBatchResponse,
    JournalDraftPayload,
    JournalListQuery,
    JournalPage,
    JournalResponse,
)


JournalIdPath = Annotated[int, Path(ge=1)]
IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128)]


@contextmanager
def _http_errors() -> Iterator[None]:
    try:
        yield
    except service.JournalNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except service.JournalAccessError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except service.JournalConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except service.JournalValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


def list_journals(
    query: Annotated[JournalListQuery, Query()],
    db: DbSession,
    actor: CurrentUser,
) -> JournalPage:
    scope = resolve_branch(db, actor, query.branch_id, allow_all=True)
    journals, total, draft_count, posted_count = service.list_journals(db, query, scope)
    return JournalPage(
        items=[JournalResponse.from_journal(journal) for journal in journals],
        total=total,
        page=query.page,
        page_size=query.page_size,
        draft_count=draft_count,
        posted_count=posted_count,
    )


def export_journals(
    query: Annotated[JournalListQuery, Query()],
    db: DbSession,
    actor: CurrentUser,
) -> list[JournalResponse]:
    scope = resolve_branch(db, actor, query.branch_id, allow_all=True)
    journals, _, _, _ = service.list_journals(db, query, scope, export_all=True)
    return [JournalResponse.from_journal(journal) for journal in journals]


def get_journal(
    journal_id: JournalIdPath, db: DbSession, actor: CurrentUser, branch_id: BranchSelection = None,
) -> JournalResponse:
    scope = resolve_branch(db, actor, branch_id, allow_all=True)
    with _http_errors():
        journal = service.get_journal(db, journal_id, scope)
    return JournalResponse.from_journal(journal)


def create_journal_batch(
    payload: CreateJournalBatchRequest,
    idempotency_key: IdempotencyKey,
    actor: AccountantActor,
    db: DbSession,
) -> CreateJournalBatchResponse:
    with _http_errors():
        return service.create_journal_batch(db, payload, actor, idempotency_key)


def update_journal(
    journal_id: JournalIdPath,
    payload: JournalDraftPayload,
    actor: AccountantActor,
    db: DbSession,
) -> JournalResponse:
    with _http_errors():
        journal = service.update_journal(db, journal_id, payload, actor)
    return JournalResponse.from_journal(journal)


def delete_journal(
    journal_id: JournalIdPath,
    actor: AccountantActor,
    db: DbSession,
) -> None:
    with _http_errors():
        service.delete_journal(db, journal_id, actor)


def post_journal(
    journal_id: JournalIdPath,
    actor: AccountantActor,
    db: DbSession,
) -> JournalResponse:
    with _http_errors():
        journal = service.post_journal(db, journal_id, actor)
    return JournalResponse.from_journal(journal)
