"""Operasi, aturan akuntansi, penomoran, dan transaksi Jurnal Umum."""
from collections import defaultdict
from collections.abc import Sequence
from datetime import date, datetime, timedelta, timezone as timezone_type
from decimal import Decimal
from hashlib import sha256
import json
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import ColumnElement, delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.config import get_settings
from app.database.models.account import Account
from app.database.models.branch import Branch
from app.database.models.enums import (
    AccountStatus,
    JournalNumberMode,
    JournalSource,
    JournalStatus,
    JournalType,
    UserRole,
)
from app.database.models.journal import (
    POSTED_JOURNAL_FILTER,
    Journal,
    JournalCodeSequence,
    JournalDetail,
    JournalIdempotency,
)
from app.database.models.user import User
from app.middleware.branch_scope import BranchScope, branch_condition, lock_accountant_branch
from app.services.branches.service import accounting_config
from app.services.journals.schemas import (
    CreateJournalBatchRequest,
    CreateJournalBatchResponse,
    JournalDraftPayload,
    JournalLineInput,
    JournalListQuery,
    JournalPage,
    JournalResponse,
)


class JournalNotFoundError(Exception):
    pass


class JournalAccessError(Exception):
    pass


class JournalConflictError(Exception):
    pass


class JournalValidationError(Exception):
    pass


def _payload_hash(payload: CreateJournalBatchRequest) -> str:
    canonical = json.dumps(
        payload.model_dump(mode="json", by_alias=True),
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return sha256(canonical.encode("utf-8")).hexdigest()


def _normalized_code(value: str) -> str:
    return value.strip().upper()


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


def _amounts(payload: JournalDraftPayload, *, journal_index: int | None = None) -> None:
    validate_journal_lines(payload.lines, journal_index=journal_index)


def validate_journal_lines(lines: Sequence[JournalLineInput], *, journal_index: int | None = None) -> None:
    total_debit = Decimal("0.00")
    total_credit = Decimal("0.00")
    debit_accounts: set[str] = set()
    credit_accounts: set[str] = set()
    prefix = f"Jurnal {journal_index + 1}: " if journal_index is not None else ""
    for line_index, line in enumerate(lines):
        debit = Decimal(line.debit)
        credit = Decimal(line.credit)
        if (debit > 0) == (credit > 0):
            raise JournalValidationError(
                f"{prefix}baris {line_index + 1}: isi tepat satu sisi debit atau kredit positif."
            )
        if debit > 0:
            debit_accounts.add(line.account_code)
        if credit > 0:
            credit_accounts.add(line.account_code)
        total_debit += debit
        total_credit += credit
    conflicting_accounts = sorted(debit_accounts & credit_accounts)
    if conflicting_accounts:
        account_codes = ", ".join(conflicting_accounts)
        raise JournalValidationError(
            f"{prefix}akun {account_codes} tidak boleh digunakan pada sisi debit "
            "dan kredit dalam jurnal yang sama."
        )
    if total_debit <= 0 or total_debit != total_credit:
        raise JournalValidationError(
            f"{prefix}total debit dan kredit harus positif dan sama persis."
        )


def _lock_and_validate_accounts(
    db: Session,
    payloads: Sequence[JournalDraftPayload],
    branch_id: int,
) -> dict[str, Account]:
    codes = sorted({line.account_code for payload in payloads for line in payload.lines})
    by_code = _lock_accounts(db, codes, branch_id)
    for journal_index, payload in enumerate(payloads):
        _amounts(payload, journal_index=journal_index if len(payloads) > 1 else None)
        for line_index, line in enumerate(payload.lines):
            account = by_code.get(line.account_code)
            if account is None or account.status != AccountStatus.ACTIVE:
                prefix = f"Jurnal {journal_index + 1}, " if len(payloads) > 1 else ""
                raise JournalValidationError(
                    f"{prefix}baris {line_index + 1}: akun {line.account_code} tidak ditemukan atau nonaktif."
                )
    return by_code


def validate_journal_proposal(db: Session, payload: JournalDraftPayload, branch_id: int) -> None:
    """Validate one proposed journal with the same rules used when saving."""
    _lock_and_validate_accounts(db, [payload], branch_id)


def _lock_accounts(db: Session, codes: Sequence[str], branch_id: int) -> dict[str, Account]:
    accounts = db.scalars(
        select(Account)
        .where(Account.branch_id == branch_id, Account.kode_akun.in_(codes))
        .order_by(Account.kode_akun)
        .with_for_update()
    ).all()
    return {account.kode_akun: account for account in accounts}


def classify_transaction_code(payload: JournalDraftPayload, cash_codes: set[str]) -> str:
    """Klasifikasikan nomor berdasarkan mutasi kode kas/bank yang eksplisit."""
    net: defaultdict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    for line in payload.lines:
        if line.account_code in cash_codes:
            net[line.account_code] += Decimal(line.debit) - Decimal(line.credit)

    positive = {code for code, value in net.items() if value > 0}
    negative = {code for code, value in net.items() if value < 0}
    all_cash = all(line.account_code in cash_codes for line in payload.lines)
    if all_cash and positive and negative and len(positive | negative) >= 2:
        return "TRF"
    if positive and not negative:
        return "IN"
    if negative and not positive:
        return "OUT"
    return "GEN"


def _ensure_sequence_rows(db: Session, creation_date: date, code_types: set[str], branch_id: int) -> None:
    table = JournalCodeSequence.__table__
    dialect = db.get_bind().dialect.name
    for code_type in sorted(code_types):
        values = {
            "branch_id": branch_id,
            "tanggal_pembuatan": creation_date,
            "tipe_kode": code_type,
            "last_value": 0,
        }
        if dialect == "mysql":
            from sqlalchemy.dialects.mysql import insert as dialect_insert

            statement = dialect_insert(table).values(**values)
            statement = statement.on_duplicate_key_update(last_value=table.c.last_value)
            db.execute(statement)
        elif dialect == "sqlite":
            from sqlalchemy.dialects.sqlite import insert as dialect_insert

            statement = dialect_insert(table).values(**values).on_conflict_do_nothing(
                index_elements=["branch_id", "tanggal_pembuatan", "tipe_kode"]
            )
            db.execute(statement)
        else:
            existing = db.scalar(
                select(JournalCodeSequence.id).where(
                    JournalCodeSequence.branch_id == branch_id,
                    JournalCodeSequence.tanggal_pembuatan == creation_date,
                    JournalCodeSequence.tipe_kode == code_type,
                )
            )
            if existing is None:
                db.add(JournalCodeSequence(**values))
    db.flush()


def _locked_sequences(
    db: Session,
    creation_date: date,
    code_types: set[str],
    branch_id: int,
) -> dict[str, JournalCodeSequence]:
    _ensure_sequence_rows(db, creation_date, code_types, branch_id)
    rows = db.scalars(
        select(JournalCodeSequence)
        .where(
            JournalCodeSequence.branch_id == branch_id,
            JournalCodeSequence.tanggal_pembuatan == creation_date,
            JournalCodeSequence.tipe_kode.in_(sorted(code_types)),
        )
        .order_by(JournalCodeSequence.tipe_kode)
        .with_for_update()
    ).all()
    return {row.tipe_kode: row for row in rows}


def _next_code(
    sequence: JournalCodeSequence,
    creation_date: date,
    used_codes: set[str],
) -> str:
    while True:
        sequence.last_value += 1
        candidate = (
            f"TRX-{creation_date:%Y%m%d}-{sequence.tipe_kode}-{sequence.last_value:05d}"
        )
        if candidate not in used_codes:
            used_codes.add(candidate)
            return candidate


def _assert_manageable(journal: Journal, actor: User) -> None:
    if journal.jenis_jurnal != JournalType.GENERAL:
        raise JournalConflictError("Hanya jurnal GENERAL yang dapat dikelola layanan ini.")
    if actor.role != UserRole.ACCOUNTANT or journal.created_by != actor.id:
        raise JournalAccessError("ACCOUNTANT hanya dapat mengelola jurnal miliknya.")


def ensure_journal_editable(journal: Journal) -> None:
    if journal.status != JournalStatus.DRAFT:
        raise JournalConflictError("Hanya jurnal DRAFT yang dapat diedit.")


def _journal_options():
    return (
        selectinload(Journal.details).selectinload(JournalDetail.account),
        joinedload(Journal.creator).load_only(User.nama),
    )


def get_journal(db: Session, journal_id: int, scope: BranchScope, *, for_update: bool = False) -> Journal:
    statement = (
        select(Journal)
        .where(Journal.id == journal_id, branch_condition(Journal.branch_id, scope))
    )
    if for_update:
        statement = statement.options(joinedload(Journal.details).joinedload(JournalDetail.account))
        statement = statement.with_for_update().execution_options(populate_existing=True)
    else:
        statement = statement.options(*_journal_options())
    journal = db.execute(statement).unique().scalar_one_or_none()
    if journal is None:
        raise JournalNotFoundError("Jurnal tidak ditemukan.")
    return journal


def _filter_conditions(query: JournalListQuery) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    if query.search:
        detail_match = Journal.details.any(
            JournalDetail.account.has(or_(
                Account.kode_akun.icontains(query.search, autoescape=True),
                Account.nama_akun.icontains(query.search, autoescape=True),
            ))
        )
        conditions.append(
            or_(
                Journal.nomor_jurnal.icontains(query.search, autoescape=True),
                Journal.deskripsi.icontains(query.search, autoescape=True),
                detail_match,
            )
        )
    if query.date_from is not None:
        conditions.append(Journal.tanggal >= query.date_from)
    if query.date_to is not None:
        conditions.append(Journal.tanggal <= query.date_to)
    if query.status is not None:
        conditions.append(Journal.status == query.status)
    if query.source is not None:
        conditions.append(Journal.sumber == query.source)
    if query.account_code:
        conditions.append(
            Journal.details.any(JournalDetail.account.has(Account.kode_akun == query.account_code))
        )
    return conditions


def _journal_listing(conditions: list[ColumnElement[bool]]):
    return (
        select(Journal)
        .where(*conditions)
        .options(*_journal_options())
        .order_by(Journal.tanggal.desc(), Journal.id.desc())
    )


def list_journals(db: Session, query: JournalListQuery, scope: BranchScope) -> JournalPage:
    conditions = [branch_condition(Journal.branch_id, scope), *_filter_conditions(query)]
    counts = dict(db.execute(
        select(Journal.status, func.count()).where(*conditions).group_by(Journal.status)
    ).all())
    debit, credit = db.execute(
        select(func.sum(JournalDetail.debit), func.sum(JournalDetail.kredit))
        .select_from(Journal)
        .join(Journal.details)
        .where(*conditions, POSTED_JOURNAL_FILTER)
    ).one()
    statement = _journal_listing(conditions).offset((query.page - 1) * query.page_size).limit(query.page_size)
    return JournalPage(
        items=[JournalResponse.from_journal(journal) for journal in db.scalars(statement)],
        total=sum(counts.values()),
        page=query.page,
        page_size=query.page_size,
        draft_count=counts.get(JournalStatus.DRAFT, 0),
        posted_count=counts.get(JournalStatus.POSTED, 0),
        posted_total_debit=format(debit or Decimal(0), ".2f"),
        posted_total_credit=format(credit or Decimal(0), ".2f"),
    )


def export_journals(db: Session, query: JournalListQuery, scope: BranchScope) -> Sequence[Journal]:
    conditions = [branch_condition(Journal.branch_id, scope), *_filter_conditions(query)]
    return db.scalars(_journal_listing(conditions)).all()


def _existing_idempotency(
    db: Session,
    branch_id: int,
    actor_id: int,
    key: str,
) -> JournalIdempotency | None:
    return db.scalar(
        select(JournalIdempotency).where(
            JournalIdempotency.branch_id == branch_id,
            JournalIdempotency.user_id == actor_id,
            JournalIdempotency.operation == "CREATE_BATCH",
            JournalIdempotency.idempotency_key == key,
        ).with_for_update()
    )


def _replay(
    db: Session,
    record: JournalIdempotency,
    payload_hash: str,
) -> CreateJournalBatchResponse:
    if record.payload_hash != payload_hash:
        raise JournalConflictError(
            "Idempotency-Key sudah digunakan untuk payload yang berbeda."
        )
    if record.response_json is None:
        raise JournalConflictError("Request dengan Idempotency-Key ini sedang diproses.")
    result = CreateJournalBatchResponse.model_validate_json(record.response_json)
    scoped_ids = set(db.scalars(
        select(Journal.id).where(Journal.branch_id == record.branch_id, Journal.id.in_(result.journal_ids))
        .with_for_update(read=True)
    ))
    if scoped_ids != set(result.journal_ids):
        raise JournalConflictError("Hasil permintaan sebelumnya tidak tersedia di cabang ini.")
    return result


def create_journal_batch(
    db: Session,
    payload: CreateJournalBatchRequest,
    actor: User,
    idempotency_key: str,
    *,
    commit: bool = True,
) -> CreateJournalBatchResponse:
    """Create a batch; commit=False leaves successful writes to the caller's transaction."""
    key = idempotency_key.strip()
    if not key or len(key) > 128:
        raise JournalValidationError("Idempotency-Key wajib diisi dan maksimal 128 karakter.")
    fingerprint = _payload_hash(payload)
    try:
        branch = lock_accountant_branch(db, actor)
        branch_id = branch.id
        existing = _existing_idempotency(db, branch_id, actor.id, key)
        if existing is not None:
            result = _replay(db, existing, fingerprint)
            if commit:
                db.commit()
            return result
        record = JournalIdempotency(
            branch_id=branch_id, user_id=actor.id, operation="CREATE_BATCH",
            idempotency_key=key, payload_hash=fingerprint, response_json=None,
        )
        db.add(record)
        db.flush()
        accounts = _lock_and_validate_accounts(db, payload.journals, branch_id)
        cash_codes = set(accounting_config(branch).journal_cash_bank_account_codes)

        manual_codes = [_normalized_code(item.transaction_code) for item in payload.journals]
        nonempty_manual = [code for code in manual_codes if code]
        if len(nonempty_manual) != len(set(nonempty_manual)):
            raise JournalConflictError("Nomor jurnal manual duplikat dalam batch.")

        existing_codes = {
            code.upper()
            for code in db.scalars(select(Journal.nomor_jurnal).where(Journal.branch_id == branch_id)
                                   .with_for_update(read=True)).all()
        }
        duplicates = existing_codes.intersection(nonempty_manual)
        if duplicates:
            raise JournalConflictError(
                f"Nomor jurnal {sorted(duplicates)[0]} sudah digunakan."
            )

        creation_date = _business_date()
        auto_types = {
            classify_transaction_code(item, cash_codes)
            for item, code in zip(payload.journals, manual_codes, strict=True)
            if not code
        }
        sequences = (
            _locked_sequences(db, creation_date, auto_types, branch_id) if auto_types else {}
        )
        used_codes = existing_codes | set(nonempty_manual)
        created: list[Journal] = []
        codes: list[str] = []
        for item, manual_code in zip(payload.journals, manual_codes, strict=True):
            if manual_code:
                code = manual_code
                mode = JournalNumberMode.MANUAL
            else:
                code_type = classify_transaction_code(item, cash_codes)
                code = _next_code(sequences[code_type], creation_date, used_codes)
                mode = JournalNumberMode.AUTO
            journal = Journal(
                branch_id=branch_id,
                nomor_jurnal=code,
                tanggal=item.transaction_date,
                deskripsi=item.description,
                jenis_jurnal=JournalType.GENERAL,
                status=JournalStatus.DRAFT,
                sumber=payload.source,
                numbering_mode=mode,
                created_by=actor.id,
            )
            db.add(journal)
            db.flush()
            db.add_all(
                [
                    JournalDetail(
                        branch_id=branch_id,
                        journal_id=journal.id,
                        line_no=index,
                        account_id=accounts[line.account_code].id,
                        debit=Decimal(line.debit),
                        kredit=Decimal(line.credit),
                    )
                    for index, line in enumerate(item.lines, start=1)
                ]
            )
            created.append(journal)
            codes.append(code)
        db.flush()
        result = CreateJournalBatchResponse(
            created=len(created),
            journal_ids=[journal.id for journal in created],
            transaction_codes=codes,
            cash_classification_configured=bool(cash_codes),
        )
        record.response_json = result.model_dump_json(by_alias=True)
        if commit:
            db.commit()
        return result
    except JournalConflictError:
        db.rollback()
        raise
    except JournalValidationError:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise JournalConflictError(
            "Nomor jurnal atau Idempotency-Key berbenturan dengan request lain."
        ) from exc
    except Exception:
        db.rollback()
        raise


def _manual_code_available(db: Session, code: str, journal_id: int, branch_id: int) -> None:
    duplicate = db.scalar(
        select(Journal.id).where(
            Journal.branch_id == branch_id,
            Journal.id != journal_id,
            func.upper(Journal.nomor_jurnal) == code,
        ).with_for_update(read=True)
    )
    if duplicate is not None:
        raise JournalConflictError(f"Nomor jurnal {code} sudah digunakan.")


def update_journal(
    db: Session,
    journal_id: int,
    payload: JournalDraftPayload,
    actor: User,
) -> Journal:
    try:
        branch = lock_accountant_branch(db, actor)
        journal = get_journal(db, journal_id, branch, for_update=True)
        _assert_manageable(journal, actor)
        ensure_journal_editable(journal)
        accounts = _lock_and_validate_accounts(db, [payload], branch.id)

        if journal.numbering_mode == JournalNumberMode.MANUAL:
            code = _normalized_code(payload.transaction_code)
            if not code:
                raise JournalValidationError("Nomor jurnal manual tidak boleh kosong saat diedit.")
            _manual_code_available(db, code, journal.id, branch.id)
            journal.nomor_jurnal = code
        journal.tanggal = payload.transaction_date
        journal.deskripsi = payload.description

        db.execute(delete(JournalDetail).where(
            JournalDetail.branch_id == branch.id, JournalDetail.journal_id == journal.id,
        ))
        db.flush()
        db.add_all(
            [
                JournalDetail(
                    branch_id=branch.id,
                    journal_id=journal.id,
                    line_no=index,
                    account_id=accounts[line.account_code].id,
                    debit=Decimal(line.debit),
                    kredit=Decimal(line.credit),
                )
                for index, line in enumerate(payload.lines, start=1)
            ]
        )
        db.commit()
    except (JournalConflictError, JournalValidationError, JournalAccessError):
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise JournalConflictError("Nomor jurnal sudah digunakan.") from exc
    except Exception:
        db.rollback()
        raise
    return get_journal(db, journal_id, branch)


def delete_journal(db: Session, journal_id: int, actor: User) -> None:
    try:
        branch = lock_accountant_branch(db, actor)
        journal = get_journal(db, journal_id, branch, for_update=True)
        _assert_manageable(journal, actor)
        if journal.status != JournalStatus.DRAFT:
            raise JournalConflictError("Hanya jurnal DRAFT yang dapat dihapus.")
        db.execute(delete(JournalDetail).where(
            JournalDetail.branch_id == branch.id, JournalDetail.journal_id == journal.id,
        ))
        db.delete(journal)
        db.commit()
    except (JournalConflictError, JournalValidationError, JournalAccessError):
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


def post_journal(db: Session, journal_id: int, actor: User) -> Journal:
    try:
        branch = lock_accountant_branch(db, actor)
        snapshot = get_journal(db, journal_id, branch, for_update=True)
        _assert_manageable(snapshot, actor)
        if snapshot.status == JournalStatus.POSTED:
            db.rollback()
            return get_journal(db, journal_id, branch)
        payload = JournalDraftPayload(
            transactionCode=snapshot.nomor_jurnal,
            transactionDate=snapshot.tanggal,
            description=snapshot.deskripsi,
            lines=[
                {
                    "accountCode": detail.kode_akun,
                    "debit": format(detail.debit, ".2f"),
                    "credit": format(detail.kredit, ".2f"),
                }
                for detail in snapshot.details
            ],
        )
        _lock_and_validate_accounts(db, [payload], branch.id)
        snapshot.status = JournalStatus.POSTED
        db.commit()
    except (JournalConflictError, JournalValidationError, JournalAccessError):
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise
    return get_journal(db, journal_id, branch)
