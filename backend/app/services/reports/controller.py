"""Controller HTTP laporan keuangan."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import HTTPException, Query, status

from app.middleware.branch_scope import CurrentUser, DbSession, resolve_branch
from app.services.reports import service
from app.services.reports.schemas import (
    BalanceSheetQuery,
    BalanceSheetResponse,
    ProfitLossQuery,
    ProfitLossResponse,
)




@contextmanager
def _http_errors() -> Iterator[None]:
    try:
        yield
    except service.ReportDataIntegrityError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


def get_profit_loss(query: Annotated[ProfitLossQuery, Query()], db: DbSession, actor: CurrentUser) -> ProfitLossResponse:
    branch = resolve_branch(db, actor, query.branch_id)
    with _http_errors():
        return service.get_profit_loss(db, query, branch, visible_only=True)


def get_balance_sheet(query: Annotated[BalanceSheetQuery, Query()], db: DbSession, actor: CurrentUser) -> BalanceSheetResponse:
    branch = resolve_branch(db, actor, query.branch_id)
    with _http_errors():
        return service.get_balance_sheet(db, query, branch, visible_only=True)
