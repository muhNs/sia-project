"""Operasi CRUD, aturan bisnis, dan transaksi database untuk Chart of Accounts."""
from collections.abc import Iterator, Sequence
from contextlib import contextmanager

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models.account import Account
from app.database.models.enums import JournalStatus
from app.database.models.journal import Journal, JournalDetail
from app.services.coa.schemas import AccountInput, AccountListQuery


class AccountNotFoundError(Exception):
    pass


class AccountConflictError(Exception):
    pass


@contextmanager
def _account_write(db: Session) -> Iterator[None]:
    try:
        yield
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        mysql_code = exc.orig.args[0] if exc.orig.args else None
        if mysql_code == 1062:
            raise AccountConflictError("Kode akun sudah digunakan.") from exc
        if mysql_code == 1451:
            raise AccountConflictError("Akun masih dirujuk oleh detail jurnal.") from exc
        raise
    except Exception:
        db.rollback()
        raise


def _has_journal_detail(db: Session, kode_akun: str, *, posted_only: bool = False) -> bool:
    statement = select(JournalDetail.id).where(JournalDetail.kode_akun == kode_akun)
    if posted_only:
        statement = statement.join(Journal, Journal.id == JournalDetail.journal_id).where(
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

    if query.status is not None:
        conditions.append(Account.status == query.status)

    return conditions


def get_all_account(db: Session, query: AccountListQuery) -> tuple[Sequence[Account], int]:
    conditions = filter_akun(query)
    total = db.execute(select(func.count()).select_from(Account).where(*conditions)).scalar_one()
    offset = (query.page - 1) * query.page_size
    if offset >= total:
        return [], total

    statement = (
        select(Account)
        .where(*conditions)
        .order_by(Account.kode_akun)
        .offset(offset)
        .limit(query.page_size)
    )
    return db.scalars(statement).all(), total


def get_account_by_id(db: Session, kode_akun: str, *, for_update: bool = False) -> Account:
    account = db.get(Account, kode_akun, with_for_update=for_update, populate_existing=for_update)
    if account is None:
        raise AccountNotFoundError("Akun tidak ditemukan.")
    return account


def create_account(db: Session, payload: AccountInput) -> Account:
    account = Account(**payload.model_dump())

    with _account_write(db):
        db.add(account)
        db.flush()
        db.refresh(account)

    return account


def update_account(db: Session, kode_akun: str, payload: AccountInput) -> Account:
    with _account_write(db):
        account = get_account_by_id(db, kode_akun, for_update=True)

        if payload.kode_akun != account.kode_akun:
            if _has_journal_detail(db, account.kode_akun):
                raise AccountConflictError("Kode akun masih dirujuk oleh detail jurnal.")
        elif (
            payload.kategori_akun != account.kategori_akun
            or payload.saldo_normal != account.saldo_normal
        ) and _has_journal_detail(db, account.kode_akun, posted_only=True):
            raise AccountConflictError(
                "Kategori dan saldo normal terkunci setelah jurnal diposting."
            )

        for field_name, value in payload.model_dump().items():
            setattr(account, field_name, value)

        db.flush()
        db.refresh(account)

    return account


def delete_account(db: Session, kode_akun: str) -> None:
    with _account_write(db):
        account = get_account_by_id(db, kode_akun, for_update=True)
        db.delete(account)