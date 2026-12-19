from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response

from app.database.models.enums import UserRole
from app.middleware.authorization import require_roles
from app.middleware.branch_scope import CurrentUser, DbSession
from app.services.branches import service
from app.services.branches.schemas import (
    AccountingConfig, BranchInput, BranchPage, BranchQuery, BranchResponse, BranchStatusUpdate,
)

router = APIRouter(prefix="/branches", tags=["Branches"])
AdminOnly = Depends(require_roles(UserRole.ADMIN))
BranchId = Annotated[int, Path(ge=1, le=2**63 - 1)]


@router.get("", dependencies=[AdminOnly])
def list_branches(query: Annotated[BranchQuery, Query()], db: DbSession) -> BranchPage:
    return service.list_branches(db, query)


@router.post("", status_code=201, dependencies=[AdminOnly])
def create_branch(payload: BranchInput, db: DbSession) -> BranchResponse:
    return BranchResponse.model_validate(service.save_branch(db, payload))


@router.get("/{branch_id}")
def get_branch(branch_id: BranchId, actor: CurrentUser, db: DbSession) -> BranchResponse:
    return BranchResponse.model_validate(service.get_branch_for_actor(db, branch_id, actor))


@router.put("/{branch_id}", dependencies=[AdminOnly])
def update_branch(branch_id: BranchId, payload: BranchInput, db: DbSession) -> BranchResponse:
    return BranchResponse.model_validate(service.save_branch(db, payload, branch_id=branch_id))


@router.patch("/{branch_id}/status", dependencies=[AdminOnly])
def update_branch_status(branch_id: BranchId, payload: BranchStatusUpdate, db: DbSession) -> BranchResponse:
    return BranchResponse.model_validate(service.set_status(db, branch_id, payload.status))


@router.get("/{branch_id}/accounting-config")
def get_accounting_config(branch_id: BranchId, actor: CurrentUser, db: DbSession) -> AccountingConfig:
    return service.accounting_config(service.get_branch_for_actor(db, branch_id, actor))


@router.put("/{branch_id}/accounting-config")
def update_accounting_config(
    branch_id: BranchId, payload: AccountingConfig, actor: CurrentUser, db: DbSession, response: Response,
) -> AccountingConfig:
    result = service.update_accounting_config(db, branch_id, actor, payload)
    response.headers["X-Accounting-Config-Impact"] = "Cash and coverage changes can affect historical dashboard views."
    return result
