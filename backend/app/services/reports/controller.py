"""Controller HTTP laporan keuangan."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.services.reports import service
from app.services.reports.schemas import (
    BalanceSheetQuery,
    BalanceSheetResponse,
    ProfitLossQuery,
    ProfitLossResponse,
)


DbSession = Annotated[Session, Depends(get_db)]


@contextmanager
def _http_errors() -> Iterator[None]:
    try:
        yield
    except service.ReportDataIntegrityError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


def get_profit_loss(query: Annotated[ProfitLossQuery, Query()], db: DbSession) -> ProfitLossResponse:
    with _http_errors():
        return service.get_profit_loss(db, query)


def get_balance_sheet(query: Annotated[BalanceSheetQuery, Query()], db: DbSession) -> BalanceSheetResponse:
    with _http_errors():
        return service.get_balance_sheet(db, query)
