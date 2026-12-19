"""HTTP dependencies and error handling for the dashboard."""

from typing import Annotated

from fastapi import Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.models.enums import UserRole
from app.database.models.user import User
from app.database.session import get_db
from app.middleware.authorization import require_roles
from app.middleware.branch_scope import BranchSelection, resolve_branch
from app.services.dashboard import service
from app.services.dashboard.schemas import (
    BranchesDashboardResponse, DashboardFiltersResponse, DashboardQuery, DashboardResponse,
)
from app.services.reports.service import ReportDataIntegrityError


DbSession = Annotated[Session, Depends(get_db)]
DashboardUser = Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT))]
DashboardAdmin = Annotated[User, Depends(require_roles(UserRole.ADMIN))]


def begin_snapshot(db: DbSession) -> None:
    """Set isolation before authentication or any dashboard queries use the session."""
    dialect = db.get_bind().dialect.name
    if dialect == "mysql":
        db.connection(execution_options={"isolation_level": "REPEATABLE READ"})
    elif dialect == "sqlite":
        connection = db.connection()
        if not connection.connection.driver_connection.in_transaction:
            connection.exec_driver_sql("BEGIN")


def get_dashboard(query: Annotated[DashboardQuery, Query()], db: DbSession, actor: DashboardUser) -> DashboardResponse:
    branch = resolve_branch(db, actor, query.branch_id, accountant_all=True)
    try:
        return service.get_dashboard(db, query, branch, actor)
    except service.DashboardFilterError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ReportDataIntegrityError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


def get_filters(db: DbSession, actor: DashboardUser, branch_id: BranchSelection = None) -> DashboardFiltersResponse:
    branch = resolve_branch(db, actor, branch_id, accountant_all=True)
    try:
        return service.get_filters(db, branch, actor)
    except ReportDataIntegrityError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


def get_branches_summary(
    db: DbSession, actor: DashboardAdmin,
    period: Annotated[str | None, Query(pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$")] = None,
) -> BranchesDashboardResponse:
    try:
        return service.get_branches_summary(db, period)
    except service.DashboardFilterError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ReportDataIntegrityError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
