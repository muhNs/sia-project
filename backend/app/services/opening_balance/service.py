"""Operasi, aturan akuntansi, dan transaksi database untuk Saldo Awal."""
from collections.abc import Sequence
from datetime import date, datetime, timedelta, timezone as timezone_type
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import ValidationError
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.database.models.account import Account
from app.database.models.enums import (
    AccountCategory,
    AccountStatus,
    JournalNumberMode,
    JournalSource,
    JournalStatus,
    JournalType,
)
from app.database.models.journal import Journal, JournalDetail
from app.database.models.user import User
from app.services.opening_balance.schemas import OpeningBalancePayload


_BALANCE_SHEET_CATEGORIES = {
    AccountCategory.ASSET,
    AccountCategory.LIABILITY,
    AccountCategory.EQUITY,
}
_CREATE_ATTEMPTS = 3


class OpeningBalanceNotFoundError(Exception):
    pass


class OpeningBalanceConflictError(Exception):
    pass


class OpeningBalanceValidationError(Exception):
    pass


def _business_date() -> date:
    settings = get_settings()
    try:
        timezone = ZoneInfo(settings.business_timezone)
    except ZoneInfoNotFoundError as exc:
        if settings.business_timezone == "Asia/Jakarta":
            timezone = timezone_type(timedelta(hours=7), name="Asia/Jakarta")
        else:
            raise RuntimeError("BUSINESS_TIMEZONE tidak valid.") from exc
    return datetime.now(timezone).date()


def _journal_options():
    return selectinload(Journal.details).selectinload(JournalDetail.account)


def get_opening_balance(db: Session) -> Journal | None:
    return db.scalar(
        select(Journal)
        .where(Journal.jenis_jurnal == JournalType.OPENING)
        .options(_journal_options())
        .order_by(Journal.id)
        .limit(1)
    )


def get_opening_balance_by_id(
    db: Session,
    journal_id: int,
    *,
    for_update: bool = False,
) -> Journal:
    statement = (
        select(Journal)
        .where(
            Journal.id == journal_id,
            Journal.jenis_jurnal == JournalType.OPENING,
        )
        .options(_journal_options())
    )
    if for_update:
        statement = statement.with_for_update()
    journal = db.scalar(statement.execution_options(populate_existing=for_update))
    if journal is None:
        raise OpeningBalanceNotFoundError("Saldo awal tidak ditemukan.")
    if for_update:
        db.scalars(
            select(JournalDetail.id)
            .where(JournalDetail.journal_id == journal_id)
            .order_by(JournalDetail.line_no)
            .with_for_update()
        ).all()
    return journal


def ensure_opening_balance_editable(journal: Journal) -> None:
    if journal.status != JournalStatus.DRAFT:
        raise OpeningBalanceConflictError(
            "Saldo awal yang sudah POSTED tidak dapat diedit."
        )


def _lock_accounts(db: Session, codes: Sequence[str]) -> dict[str, Account]:
    accounts = db.scalars(
        select(Account)
        .where(Account.kode_akun.in_(sorted(set(codes))))
        .order_by(Account.kode_akun)
        .with_for_update()
    ).all()
    return {account.kode_akun: account for account in accounts}


def _validate_payload(
    payload: OpeningBalancePayload,
    accounts: dict[str, Account],
) -> None:
    total_debit = Decimal("0.00")
    total_credit = Decimal("0.00")
    canonical_codes: set[str] = set()

    for line_index, line in enumerate(payload.lines, start=1):
        account = accounts.get(line.account_code)
        if account is None:
            raise OpeningBalanceValidationError(
                f"Baris {line_index}: akun {line.account_code} tidak ditemukan."
            )
        if account.kode_akun in canonical_codes:
            raise OpeningBalanceValidationError(
                f"Baris {line_index}: akun {account.kode_akun} digunakan lebih dari satu kali."
            )
        canonical_codes.add(account.kode_akun)
        if account.status != AccountStatus.ACTIVE:
            raise OpeningBalanceValidationError(
                f"Baris {line_index}: akun {account.kode_akun} tidak aktif."
            )
        if account.kategori_akun not in _BALANCE_SHEET_CATEGORIES:
            raise OpeningBalanceValidationError(
                f"Baris {line_index}: akun {account.kode_akun} bukan akun aset, liabilitas, atau ekuitas."
            )

        debit = Decimal(line.debit)
        credit = Decimal(line.credit)
        if (debit > 0) == (credit > 0):
            raise OpeningBalanceValidationError(
                f"Baris {line_index}: isi tepat satu sisi debit atau kredit positif."
            )
        total_debit += debit
        total_credit += credit

    if total_debit <= 0 or total_debit != total_credit:
        raise OpeningBalanceValidationError(
            "Total debit dan kredit harus positif dan sama persis."
        )


def _next_opening_code(db: Session, creation_date: date) -> str:
    prefix = f"OPEN-{creation_date:%Y%m%d}-"
    used = set(
        db.scalars(
            select(Journal.nomor_jurnal).where(Journal.nomor_jurnal.like(f"{prefix}%"))
        ).all()
    )
    for sequence in range(1, 100000):
        candidate = f"{prefix}{sequence:05d}"
        if candidate not in used:
            return candidate
    raise OpeningBalanceConflictError("Nomor jurnal saldo awal tidak tersedia.")


def _is_duplicate_error(exc: IntegrityError) -> bool:
    mysql_code = exc.orig.args[0] if getattr(exc.orig, "args", ()) else None
    return mysql_code == 1062 or "unique" in str(exc.orig).lower()


def create_opening_balance_draft(
    db: Session,
    payload: OpeningBalancePayload,
    actor: User,
) -> Journal:
    for attempt in range(_CREATE_ATTEMPTS):
        try:
            if get_opening_balance(db) is not None:
                raise OpeningBalanceConflictError("Jurnal saldo awal sudah dibuat.")
            accounts = _lock_accounts(db, [line.account_code for line in payload.lines])
            _validate_payload(payload, accounts)
            journal = Journal(
                nomor_jurnal=_next_opening_code(db, _business_date()),
                tanggal=payload.opening_date,
                deskripsi=payload.description,
                jenis_jurnal=JournalType.OPENING,
                status=JournalStatus.DRAFT,
                sumber=JournalSource.MANUAL,
                numbering_mode=JournalNumberMode.AUTO,
                created_by=actor.id,
            )
            db.add(journal)
            db.flush()
            db.add_all(
                [
                    JournalDetail(
                        journal_id=journal.id,
                        line_no=index,
                        kode_akun=line.account_code,
                        debit=Decimal(line.debit),
                        kredit=Decimal(line.credit),
                    )
                    for index, line in enumerate(payload.lines, start=1)
                ]
            )
            db.commit()
            return get_opening_balance_by_id(db, journal.id)
        except (OpeningBalanceConflictError, OpeningBalanceValidationError):
            db.rollback()
            raise
        except IntegrityError as exc:
            db.rollback()
            if not _is_duplicate_error(exc):
                raise
            if get_opening_balance(db) is not None:
                raise OpeningBalanceConflictError(
                    "Jurnal saldo awal sudah dibuat."
                ) from exc
            if attempt + 1 == _CREATE_ATTEMPTS:
                raise OpeningBalanceConflictError(
                    "Nomor jurnal saldo awal berbenturan dengan request lain."
                ) from exc
        except Exception:
            db.rollback()
            raise
    raise OpeningBalanceConflictError("Jurnal saldo awal gagal dibuat.")


def update_opening_balance_draft(
    db: Session,
    journal_id: int,
    payload: OpeningBalancePayload,
) -> Journal:
    try:
        snapshot = get_opening_balance_by_id(db, journal_id)
        locked_codes = sorted(
            {detail.kode_akun for detail in snapshot.details}
            | {line.account_code for line in payload.lines}
        )
        accounts = _lock_accounts(db, locked_codes)
        journal = get_opening_balance_by_id(db, journal_id, for_update=True)
        actual_codes = {detail.kode_akun for detail in journal.details}
        if not actual_codes.issubset(accounts):
            raise OpeningBalanceConflictError(
                "Detail saldo awal berubah; muat ulang lalu ulangi request."
            )
        ensure_opening_balance_editable(journal)
        _validate_payload(payload, accounts)

        journal.tanggal = payload.opening_date
        journal.deskripsi = payload.description
        db.execute(delete(JournalDetail).where(JournalDetail.journal_id == journal.id))
        db.flush()
        db.add_all(
            [
                JournalDetail(
                    journal_id=journal.id,
                    line_no=index,
                    kode_akun=line.account_code,
                    debit=Decimal(line.debit),
                    kredit=Decimal(line.credit),
                )
                for index, line in enumerate(payload.lines, start=1)
            ]
        )
        db.commit()
    except (
        OpeningBalanceNotFoundError,
        OpeningBalanceConflictError,
        OpeningBalanceValidationError,
    ):
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise
    return get_opening_balance_by_id(db, journal_id)


def _payload_from_journal(journal: Journal) -> OpeningBalancePayload:
    try:
        return OpeningBalancePayload(
            openingDate=journal.tanggal,
            description=journal.deskripsi,
            lines=[
                {
                    "accountCode": detail.kode_akun,
                    "debit": format(detail.debit, ".2f"),
                    "credit": format(detail.kredit, ".2f"),
                }
                for detail in journal.details
            ],
        )
    except ValidationError as exc:
        raise OpeningBalanceValidationError(
            "Detail saldo awal tersimpan tidak valid."
        ) from exc


def post_opening_balance(db: Session, journal_id: int) -> Journal:
    try:
        snapshot = get_opening_balance_by_id(db, journal_id)
        if snapshot.status == JournalStatus.POSTED:
            db.rollback()
            return get_opening_balance_by_id(db, journal_id)

        locked_codes = sorted({detail.kode_akun for detail in snapshot.details})
        accounts = _lock_accounts(db, locked_codes)
        journal = get_opening_balance_by_id(db, journal_id, for_update=True)
        snapshot_details = [
            (detail.line_no, detail.kode_akun, detail.debit, detail.kredit)
            for detail in snapshot.details
        ]
        current_details = [
            (detail.line_no, detail.kode_akun, detail.debit, detail.kredit)
            for detail in journal.details
        ]
        if current_details != snapshot_details:
            raise OpeningBalanceConflictError(
                "Detail saldo awal berubah; muat ulang lalu ulangi request."
            )
        if journal.status == JournalStatus.POSTED:
            db.rollback()
            return get_opening_balance_by_id(db, journal_id)
        payload = _payload_from_journal(journal)
        _validate_payload(payload, accounts)
        journal.status = JournalStatus.POSTED
        db.commit()
    except (
        OpeningBalanceNotFoundError,
        OpeningBalanceConflictError,
        OpeningBalanceValidationError,
    ):
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise
    return get_opening_balance_by_id(db, journal_id)
