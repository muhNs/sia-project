"""Terima request, panggil service Saldo Awal, dan bentuk respons HTTP."""
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import HTTPException, Path, status

from app.middleware.branch_scope import AccountantActor, DbSession, SingleBranch
from app.services.opening_balance import service
from app.services.opening_balance.schemas import (
    OpeningBalancePayload,
    OpeningBalanceResponse,
)


JournalIdPath = Annotated[int, Path(ge=1)]


@contextmanager
def _http_errors() -> Iterator[None]:
    try:
        yield
    except service.OpeningBalanceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except service.OpeningBalanceConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except service.OpeningBalanceValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


def get_opening_balance(db: DbSession, branch: SingleBranch) -> OpeningBalanceResponse | None:
    journal = service.get_opening_balance(db, branch)
    return OpeningBalanceResponse.from_journal(journal) if journal is not None else None


def create_opening_balance(
    payload: OpeningBalancePayload,
    actor: AccountantActor,
    db: DbSession,
) -> OpeningBalanceResponse:
    with _http_errors():
        journal = service.create_opening_balance_draft(db, payload, actor)
    return OpeningBalanceResponse.from_journal(journal)


def update_opening_balance(
    journal_id: JournalIdPath,
    payload: OpeningBalancePayload,
    db: DbSession,
    actor: AccountantActor,
) -> OpeningBalanceResponse:
    with _http_errors():
        journal = service.update_opening_balance_draft(db, journal_id, payload, actor)
    return OpeningBalanceResponse.from_journal(journal)


def post_opening_balance(
    journal_id: JournalIdPath,
    db: DbSession,
    actor: AccountantActor,
) -> OpeningBalanceResponse:
    with _http_errors():
        journal = service.post_opening_balance(db, journal_id, actor)
    return OpeningBalanceResponse.from_journal(journal)
