"""Controller HTTP Buku Besar."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.services.ledger import service
from app.services.ledger.schemas import LedgerExportResponse, LedgerQuery, LedgerResponse

DbSession = Annotated[Session, Depends(get_db)]


@contextmanager
def _http_errors() -> Iterator[None]:
    try:
        yield
    except service.LedgerAccountNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


def get_ledger(query: Annotated[LedgerQuery, Query()], db: DbSession) -> LedgerResponse:
    with _http_errors():
        return service.get_ledger(db, query)


def export_ledger(query: Annotated[LedgerQuery, Query()], db: DbSession) -> LedgerExportResponse:
    with _http_errors():
        ledger = service.get_ledger(db, query, export_all=True)
    return LedgerExportResponse(
        account=ledger.account,
        period=ledger.period,
        summary=ledger.summary,
        entries=ledger.entries,
    )
