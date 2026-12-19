"""Branch selection and transactional write authorization."""

from typing import Annotated, Literal
from datetime import UTC, datetime

from fastapi import Depends, HTTPException, Query
from sqlalchemy import select, true
from sqlalchemy.orm import Session

from app.database.models.auth_session import AuthSession
from app.database.models.branch import Branch
from app.database.models.enums import UserRole
from app.database.models.user import User
from app.database.session import get_db
from app.middleware.authentication import authenticate

BranchScope = Branch | Literal["all"]
BranchSelection = Annotated[str | None, Query(alias="branchId", max_length=20)]
CurrentUser = Annotated[User, Depends(authenticate)]
DbSession = Annotated[Session, Depends(get_db)]


def resolve_branch(
    db: Session, actor: User, requested: str | int | None, *,
    allow_all: bool = False, accountant_all: bool = False,
) -> BranchScope:
    if requested is None or requested == "all":
        if actor.role == UserRole.ADMIN:
            if allow_all:
                return "all"
            raise HTTPException(422, "Pilih satu cabang.")
        if requested == "all" and not accountant_all:
            raise HTTPException(403, "Akses seluruh cabang tidak diizinkan.")
        branch_id = actor.branch_id
    else:
        raw = str(requested)
        if not raw.isascii() or not raw.isdecimal() or len(raw) > 19 or not 0 < int(raw) < 2**63:
            raise HTTPException(422, "branchId harus berupa ID cabang yang valid.")
        branch_id = int(raw)
        if actor.role == UserRole.ACCOUNTANT and branch_id != actor.branch_id:
            raise HTTPException(403, "Cabang tidak diizinkan.")

    branch = db.get(Branch, branch_id) if branch_id is not None else None
    if actor.role == UserRole.ACCOUNTANT and (branch is None or not branch.status):
        raise HTTPException(401, "Sesi autentikasi tidak valid.")
    if branch is None:
        raise HTTPException(404, "Cabang tidak ditemukan.")
    return branch


def single_branch(db: DbSession, actor: CurrentUser, branch_id: BranchSelection = None) -> Branch:
    return resolve_branch(db, actor, branch_id)


def accountant_actor(db: DbSession, actor: CurrentUser, branch_id: BranchSelection = None) -> User:
    if actor.role != UserRole.ACCOUNTANT:
        raise HTTPException(403, "Hanya ACCOUNTANT yang dapat mengubah data akuntansi.")
    resolve_branch(db, actor, branch_id)
    return actor


def branch_condition(column, scope: BranchScope):
    return true() if scope == "all" else column == scope.id


def lock_accountant_branch(db: Session, actor: User) -> Branch:
    if actor.role != UserRole.ACCOUNTANT:
        raise HTTPException(403, "Hanya ACCOUNTANT yang dapat mengubah data akuntansi.")
    expected = actor.branch_id
    branch = db.get(Branch, expected, with_for_update=True, populate_existing=True) if expected else None
    current = db.get(User, actor.id, with_for_update=True, populate_existing=True)
    if branch is None or not branch.status or current is None or not current.status or current.branch_id != expected:
        raise HTTPException(401, "Sesi atau penugasan cabang sudah berubah.")
    if current.role != UserRole.ACCOUNTANT:
        raise HTTPException(403, "Hanya ACCOUNTANT yang dapat mengubah data akuntansi.")
    session_id = db.info.get("authenticated_session_id")
    if session_id is not None:
        session = db.scalar(
            select(AuthSession)
            .where(AuthSession.session_id == session_id, AuthSession.user_id == current.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if (
            session is None or session.revoked_at is not None
            or session.expires_at <= datetime.now(UTC).replace(tzinfo=None)
        ):
            raise HTTPException(401, "Sesi autentikasi tidak valid.")
    return branch


def verify_accountant(db: Session, user_id: int, branch_id: int, *, lock: bool = False) -> User:
    actor = db.get(User, user_id, populate_existing=True)
    if actor is None or not actor.status or actor.branch_id != branch_id:
        raise HTTPException(401, "Sesi atau penugasan cabang sudah berubah.")
    if actor.role != UserRole.ACCOUNTANT:
        raise HTTPException(403, "Peran pengguna tidak diizinkan.")
    if lock:
        lock_accountant_branch(db, actor)
    else:
        resolve_branch(db, actor, branch_id)
        session_id = db.info.get("authenticated_session_id")
        if session_id and not db.scalar(select(AuthSession.id).where(
            AuthSession.session_id == session_id, AuthSession.user_id == user_id,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > datetime.now(UTC).replace(tzinfo=None),
        )):
            raise HTTPException(401, "Sesi autentikasi tidak valid.")
    return actor


SingleBranch = Annotated[Branch, Depends(single_branch)]
AccountantActor = Annotated[User, Depends(accountant_actor)]
