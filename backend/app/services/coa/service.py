"""Operasi CRUD, aturan bisnis, dan transaksi database untuk Chart of Accounts."""
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
import logging

from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.report_groups import UNMAPPED, validate_report_group
from app.database.models.account import Account
from app.database.models.branch import Branch
from app.database.models.enums import AccountCategory, AccountStatus, JournalStatus
from app.database.models.journal import Journal, JournalDetail
from app.database.models.user import User
from app.middleware.branch_scope import BranchScope, branch_condition, lock_accountant_branch
from app.services.branches.service import accounting_config
from app.services.coa.schemas import AccountInput, AccountListQuery, AccountUpdate


logger = logging.getLogger(f"uvicorn.error.{__name__}")


class AccountNotFoundError(Exception):
    pass


class AccountConflictError(Exception):
    pass


class AccountValidationError(Exception):
    pass


@contextmanager
def _account_write(db: Session) -> Iterator[None]:
    try:
        yield
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        mysql_code = exc.orig.args[0] if exc.orig.args else None
        if mysql_code == 1062 or "UNIQUE constraint failed" in str(exc.orig):
            raise AccountConflictError("Kode akun sudah digunakan.") from exc
        if mysql_code == 1451 or "FOREIGN KEY constraint failed" in str(exc.orig):
            raise AccountConflictError("Akun masih dirujuk oleh detail jurnal.") from exc
        raise
    except Exception:
        db.rollback()
        raise


def _has_journal_detail(db: Session, account: Account, *, posted_only: bool = False) -> bool:
    statement = select(JournalDetail.id).where(
        JournalDetail.branch_id == account.branch_id, JournalDetail.account_id == account.id,
    )
    if posted_only:
        statement = statement.join(Journal, and_(
            Journal.id == JournalDetail.journal_id, Journal.branch_id == JournalDetail.branch_id,
        )).where(
            Journal.status == JournalStatus.POSTED
        )
    return db.scalar(statement.limit(1).with_for_update(read=True)) is not None


def filter_akun(query: AccountListQuery) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []

    if query.search:
        conditions.append(
            or_(
                Account.kode_akun.icontains(query.search, autoescape=True),
                Account.nama_akun.icontains(query.search, autoescape=True),
            )
        )

    if query.kategori_akun is not None:
        conditions.append(Account.kategori_akun == query.kategori_akun)

    if query.report_group == UNMAPPED:
        conditions.append(Account.report_group.is_(None))
    elif query.report_group is not None:
        conditions.append(Account.report_group == query.report_group)

    if query.status is not None:
        conditions.append(Account.status == query.status)

    return conditions


def get_all_account(db: Session, query: AccountListQuery, scope: BranchScope) -> tuple[Sequence[Account], int]:
    conditions = [branch_condition(Account.branch_id, scope), *filter_akun(query)]
    total = db.execute(select(func.count()).select_from(Account).where(*conditions)).scalar_one()
    offset = (query.page - 1) * query.page_size
    if offset >= total:
        return [], total

    statement = (
        select(Account)
        .where(*conditions)
        .order_by(Account.kode_akun, Account.branch_id)
        .offset(offset)
        .limit(query.page_size)
    )
    return db.scalars(statement).all(), total


def get_account_by_id(db: Session, kode_akun: str, branch: Branch, *, for_update: bool = False) -> Account:
    statement = select(Account).where(Account.branch_id == branch.id, Account.kode_akun == kode_akun)
    if for_update:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    account = db.scalar(statement)
    if account is None:
        raise AccountNotFoundError("Akun tidak ditemukan.")
    return account


def create_account(db: Session, payload: AccountInput, actor: User) -> Account:
    with _account_write(db):
        branch = lock_accountant_branch(db, actor)
        _validate_group(payload)
        account = Account(branch_id=branch.id, **payload.model_dump())
        db.add(account)
        db.flush()
        db.refresh(account)

    return account


def _check_config_references(branch: Branch, account: Account) -> None:
    config = accounting_config(branch)
    code = account.kode_akun
    if (
        code in config.journal_cash_bank_account_codes
        or code in config.dashboard_cash_account_codes
    ):
        raise AccountConflictError("Perbarui konfigurasi akuntansi cabang sebelum mengubah atau menghapus akun.")


def _validate_group(payload: AccountInput) -> None:
    try:
        validate_report_group(payload.kategori_akun, payload.report_group)
    except ValueError as exc:
        raise AccountValidationError(str(exc)) from exc


def update_account(db: Session, kode_akun: str, payload: AccountUpdate, actor: User) -> Account:
    audit = None
    with _account_write(db):
        branch = lock_accountant_branch(db, actor)
        account = get_account_by_id(db, kode_akun, branch, for_update=True)
        _validate_group(payload)

        old_group = account.report_group
        group_changed = payload.report_group != old_group
        accounting_changed = (
            payload.kategori_akun != account.kategori_akun or payload.saldo_normal != account.saldo_normal
        )

        if payload.kode_akun != account.kode_akun or payload.kategori_akun != account.kategori_akun:
            _check_config_references(branch, account)
        if payload.kode_akun != account.kode_akun:
            if _has_journal_detail(db, account):
                raise AccountConflictError("Kode akun masih dirujuk oleh detail jurnal.")
        posted = (accounting_changed or group_changed) and _has_journal_detail(db, account, posted_only=True)
        if accounting_changed and posted:
            raise AccountConflictError(
                "Kategori dan saldo normal terkunci setelah jurnal diposting."
            )

        if group_changed and posted and not payload.confirm_report_group_change:
            raise AccountConflictError(
                "Perubahan Report Group memengaruhi penyajian laporan historis. "
                "Konfirmasikan dengan confirmReportGroupChange."
            )

        for field_name, value in payload.model_dump(exclude={"confirm_report_group_change"}).items():
            setattr(account, field_name, value)

        db.flush()
        db.refresh(account)
        if group_changed and posted:
            audit = (actor.id, branch.id, account.id, old_group, payload.report_group)

    if audit is not None:
        logger.info(
            "coa.report_group_changed actor_id=%s branch_id=%s account_id=%s old_group=%s new_group=%s utc=%s",
            *audit, datetime.now(UTC).isoformat(),
        )

    return account


def delete_account(db: Session, kode_akun: str, actor: User) -> None:
    with _account_write(db):
        branch = lock_accountant_branch(db, actor)
        account = get_account_by_id(db, kode_akun, branch, for_update=True)
        _check_config_references(branch, account)
        db.delete(account)


def get_account_options(db: Session, branch: Branch, status) -> Sequence[Account]:
    return db.scalars(select(Account).where(Account.branch_id == branch.id, Account.status == status)
                      .order_by(Account.kode_akun)).all()


def search_active_accounts(
    db: Session, branch: Branch, query: str, category: AccountCategory | None = None,
) -> Sequence[Account]:
    query = " ".join(query.split())
    if not query:
        return []
    exact_code = func.lower(Account.kode_akun) == query.lower()
    exact_name = func.lower(Account.nama_akun) == query.lower()
    match = exact_code if query.isdecimal() else or_(
        exact_code, Account.nama_akun.icontains(query, autoescape=True),
        Account.subkategori_akun.icontains(query, autoescape=True),
    )
    conditions = [Account.branch_id == branch.id, Account.status == AccountStatus.ACTIVE, match]
    if category is not None:
        conditions.append(Account.kategori_akun == category)
    return db.scalars(select(Account).where(*conditions).order_by(
        exact_code.desc(), exact_name.desc(), Account.kode_akun,
    ).limit(8)).all()
