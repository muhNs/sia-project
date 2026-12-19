from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models.account import Account
from app.database.models.auth_session import AuthSession
from app.database.models.branch import Branch
from app.database.models.enums import AccountCategory, UserRole
from app.database.models.user import User
from app.middleware.branch_scope import lock_accountant_branch
from app.services.branches.schemas import AccountingConfig, BranchInput, BranchPage, BranchQuery, BranchResponse
from app.services.users.service import audit_user_event


def get_branch(db: Session, branch_id: int, *, for_update: bool = False) -> Branch:
    branch = db.get(Branch, branch_id, with_for_update=for_update, populate_existing=for_update)
    if branch is None:
        raise HTTPException(404, "Cabang tidak ditemukan.")
    return branch


def get_branch_for_actor(db: Session, branch_id: int, actor: User) -> Branch:
    if actor.role == UserRole.ACCOUNTANT and actor.branch_id != branch_id:
        raise HTTPException(404, "Cabang tidak ditemukan.")
    return get_branch(db, branch_id)


def list_branches(db: Session, query: BranchQuery) -> BranchPage:
    filters = []
    if query.search:
        filters.append(or_(
            Branch.code.icontains(query.search, autoescape=True),
            Branch.name.icontains(query.search, autoescape=True),
        ))
    if query.status != "ALL":
        filters.append(Branch.status.is_(query.status == "ACTIVE"))
    total = db.scalar(select(func.count()).select_from(Branch).where(*filters)) or 0
    pages = max(1, (total + query.page_size - 1) // query.page_size)
    page = min(query.page, pages)
    rows = db.scalars(select(Branch).where(*filters).order_by(Branch.id)
                      .offset((page - 1) * query.page_size).limit(query.page_size))
    return BranchPage(items=[BranchResponse.model_validate(row) for row in rows], total=total,
                      page=page, page_size=query.page_size, total_pages=pages)


def save_branch(db: Session, payload: BranchInput, *, branch_id: int | None = None) -> Branch:
    branch = Branch() if branch_id is None else get_branch(db, branch_id, for_update=True)
    branch.code = payload.code
    branch.name = payload.name
    branch.address = payload.address
    db.add(branch)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if "branches.code" in str(exc.orig) or "uq_branches_code" in str(exc.orig):
            raise HTTPException(409, "Kode cabang sudah digunakan.") from exc
        raise
    db.refresh(branch)
    return branch


def set_status(db: Session, branch_id: int, active: bool) -> Branch:
    try:
        branch = get_branch(db, branch_id, for_update=True)
        if branch.status and not active:
            ids = db.scalars(select(User.id).where(User.branch_id == branch_id)
                             .order_by(User.id).with_for_update()).all()
            if ids:
                db.execute(update(AuthSession).where(
                    AuthSession.user_id.in_(ids), AuthSession.revoked_at.is_(None),
                ).values(revoked_at=datetime.now(UTC).replace(tzinfo=None)))
        branch.status = active
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(branch)
    return branch


def accounting_config(branch: Branch) -> AccountingConfig:
    return AccountingConfig.model_validate(branch.accounting_config or {})


def update_accounting_config(
    db: Session, branch_id: int, actor: User, payload: AccountingConfig,
) -> AccountingConfig:
    try:
        branch = lock_accountant_branch(db, actor)
        if branch.id != branch_id:
            raise HTTPException(403, "Cabang tidak diizinkan.")
        for codes in (payload.journal_cash_bank_account_codes, payload.dashboard_cash_account_codes):
            if len(codes) != len({code.casefold() for code in codes}):
                raise HTTPException(422, "Kode akun kas tidak boleh duplikat.")
        cash = set(payload.journal_cash_bank_account_codes) | set(payload.dashboard_cash_account_codes)
        previous_groups = accounting_config(branch).dashboard_account_groups
        if ("dashboard_account_groups" in payload.model_fields_set
                and payload.dashboard_account_groups != previous_groups):
            raise HTTPException(422, "Gunakan Report Group pada CoA untuk mengubah klasifikasi akun.")
        payload = payload.model_copy(update={"dashboard_account_groups": previous_groups})
        categories = dict(db.execute(select(Account.kode_akun, Account.kategori_akun)
                                    .where(Account.branch_id == branch.id,
                                           Account.kode_akun.in_(cash))
                                    .with_for_update(read=True)).tuples().all())
        invalid = {code for code in cash if categories.get(code) != AccountCategory.ASSET}
        if invalid:
            raise HTTPException(422, f"Kode atau kategori akun tidak cocok: {', '.join(sorted(invalid))}.")
        branch.accounting_config = payload.model_dump(mode="json")
        db.commit()
    except Exception:
        db.rollback()
        raise
    audit_user_event("branch.accounting_config_updated", actor_id=actor.id, target_id=branch_id, outcome="success")
    return payload
