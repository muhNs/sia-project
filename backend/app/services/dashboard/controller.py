"""HTTP dependencies and error handling for the dashboard."""

from typing import Annotated

from fastapi import Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.models.enums import UserRole
from app.database.models.user import User
from app.database.session import get_db
from app.middleware.authorization import require_roles
from app.services.dashboard import service
from app.services.dashboard.schemas import DashboardFiltersResponse, DashboardQuery, DashboardResponse
from app.services.reports.service import ReportDataIntegrityError


DbSession = Annotated[Session, Depends(get_db)]
DashboardUser = Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT))]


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
    try:
        return service.get_dashboard(db, query, actor.id)
    except service.DashboardFilterError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ReportDataIntegrityError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


def get_filters(db: DbSession, actor: DashboardUser) -> DashboardFiltersResponse:
    return service.get_filters(db)
