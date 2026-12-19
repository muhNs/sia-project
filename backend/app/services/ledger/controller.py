"""Controller HTTP Buku Besar."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import HTTPException, Query, status

from app.middleware.branch_scope import CurrentUser, DbSession, resolve_branch
from app.services.ledger import service
from app.services.ledger.schemas import LedgerExportResponse, LedgerQuery, LedgerResponse



@contextmanager
def _http_errors() -> Iterator[None]:
    try:
        yield
    except service.LedgerAccountNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


def get_ledger(query: Annotated[LedgerQuery, Query()], db: DbSession, actor: CurrentUser) -> LedgerResponse:
    branch = resolve_branch(db, actor, query.branch_id)
    with _http_errors():
        return service.get_ledger(db, query, branch)


def export_ledger(query: Annotated[LedgerQuery, Query()], db: DbSession, actor: CurrentUser) -> LedgerExportResponse:
    branch = resolve_branch(db, actor, query.branch_id)
    with _http_errors():
        ledger = service.get_ledger(db, query, branch, export_all=True)
    return LedgerExportResponse(
        branch=ledger.branch,
        account=ledger.account,
        period=ledger.period,
        summary=ledger.summary,
        entries=ledger.entries,
    )
