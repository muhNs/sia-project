"""Scoped preview, append, deactivation and reactivation of journal references."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
import json
import logging
from time import perf_counter

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models.account import Account
from app.database.models.enums import AccountStatus, UserRole
from app.database.models.journal_reference import JournalReference
from app.database.models.user import User
from app.middleware.branch_scope import branch_condition, lock_accountant_branch, resolve_branch, verify_accountant
from app.services.journal_references import importer
from app.services.journal_references.schemas import (
    ImportIssue, ImportOptions, ImportPreview, ImportResult, PreviewSample, ReferenceDetail, ReferenceDetailLine,
    ReferenceMetadata, ReferencePage, ReferenceQuery, ReferenceSummary, StatusUpdate,
)
from app.services.journals.schemas import JournalLineInput
from app.services.journals.service import JournalValidationError, validate_journal_lines
from app.services.users.service import audit_user_event

logger = logging.getLogger(f"uvicorn.error.{__name__}")
_REF = JournalReference
_PREVIEW_SAMPLE_COUNT = 5


def _hash(payload: object) -> str:
    return sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def _parts(values: Iterable):
    items = sorted(set(values))
    for index in range(0, len(items), 500):
        yield items[index:index + 500]


def _select_accounts(db: Session, branch_id: int, column, keys: Iterable, *, current: bool = False):
    for section in _parts(keys):
        stmt = select(Account).where(Account.branch_id == branch_id, column.in_(section))
        if current:
            stmt = stmt.with_for_update(read=True).execution_options(populate_existing=True)
        yield from db.scalars(stmt)


def accounts_by_id(db: Session, branch_id: int, ids: Iterable[int], *, current: bool = False) -> dict[int, Account]:
    return {row.id: row for row in _select_accounts(db, branch_id, Account.id, ids, current=current)}


def eligible_accounts(lines: list[dict], accounts: dict[int, Account]) -> list[Account] | None:
    if not isinstance(lines, list) or not 2 <= len(lines) <= importer.MAX_LINES:
        return None
    rows = []
    for line in lines:
        if not isinstance(line, dict) or type(line.get("account_id")) is not int:
            return None
        account = accounts.get(line["account_id"])
        if account is None or account.status != AccountStatus.ACTIVE:
            return None
        rows.append(account)
    return rows


def line_account_ids(lines: list[dict]) -> set[int]:
    if not isinstance(lines, list):
        return set()
    return {line["account_id"] for line in lines if isinstance(line, dict) and type(line.get("account_id")) is int}


@dataclass
class _Candidate:
    sample: PreviewSample
    content_hash: str
    accounts: list[tuple]
    row: int


def _resolve_groups(
    db: Session, branch_id: int, groups: list[importer.ParsedGroup], *, current: bool,
) -> tuple[list[_Candidate], list[ImportIssue], list[ImportIssue], int]:
    requested = [row.line.account_code.lower() for group in groups if not group.issues for row in group.rows if row.line]
    accounts = {account.kode_akun.casefold(): account for account in _select_accounts(
        db, branch_id, func.lower(Account.kode_akun), requested, current=current,
    )}
    candidates, errors, warnings = [], [], []
    invalid = 0
    for group in groups:
        group_errors = list(group.issues)
        lines = []
        used_accounts = {}
        if not group_errors:
            for row in group.rows:
                line = row.line
                if line is None:
                    continue
                warnings.extend(ImportIssue(
                    row=row.number, group=group.code, field=key,
                    message="Kode berasal dari sel numerik. Periksa nol di depan kode pada file sumber.",
                ) for key in row.numeric_codes)
                account = accounts.get(line.account_code.casefold())
                if account is None or account.status != AccountStatus.ACTIVE:
                    group_errors.append(ImportIssue(
                        row=row.number, group=group.code, field="account_code",
                        message="Kode akun tidak ditemukan atau nonaktif pada cabang ini.",
                    ))
                    continue
                if row.account_name and importer.canonical_description(row.account_name) != importer.canonical_description(account.nama_akun):
                    warnings.append(ImportIssue(
                        row=row.number, group=group.code, field="account_name",
                        message=f"Nama akun berbeda. Nama pada CoA saat ini: {account.nama_akun}.",
                    ))
                lines.append({
                    "account_id": account.id, "account_code": account.kode_akun, "debit": line.debit, "credit": line.credit,
                })
                used_accounts[account.id] = (account.id, account.kode_akun, account.nama_akun,
                                             account.kategori_akun.value, account.report_group)
            if not group_errors:
                try:
                    validate_journal_lines([JournalLineInput(
                        account_code=line["account_code"], debit=line["debit"], credit=line["credit"],
                    ) for line in lines])
                except JournalValidationError as exc:
                    group_errors.append(ImportIssue(row=group.rows[0].number, group=group.code, field="lines", message=str(exc)))
        if group_errors:
            errors.extend(group_errors)
            invalid += 1
            continue

        sample = PreviewSample(
            source_journal_code=group.code, transaction_date=group.transaction_date,
            description=group.description, lines=lines,
        )
        content_hash = _hash([
            group.transaction_date.isoformat() if group.transaction_date else None,
            importer.canonical_description(group.description),
            sorted((line["account_id"], line["debit"], line["credit"]) for line in lines),
        ])
        candidates.append(_Candidate(sample, content_hash, sorted(used_accounts.values()), group.rows[0].number))
    return candidates, errors, warnings, invalid


def _date_conflicts(first: date | None, second: date | None) -> bool:
    return first == second or first is None or second is None


def _import_decisions(db: Session, branch_id: int, candidates: list[_Candidate], *, current: bool):
    by_hash = {}
    by_code = {}
    for column, values in (
        (_REF.content_hash, (candidate.content_hash for candidate in candidates)),
        (_REF.source_journal_code, (candidate.sample.source_journal_code for candidate in candidates)),
    ):
        for section in _parts(values):
            stmt = select(_REF.id, _REF.content_hash, _REF.source_journal_code, _REF.transaction_date, _REF.status).where(
                _REF.branch_id == branch_id, column.in_(section),
            )
            for prior in db.execute(stmt.with_for_update(read=True) if current else stmt):
                if prior.content_hash not in by_hash:
                    by_hash[prior.content_hash] = prior
                    by_code.setdefault(prior.source_journal_code, []).append(prior)

    new = []
    seen_hashes: set[str] = set()
    new_identities: dict[str, set[date | None]] = {}
    decisions = []
    errors = []
    active_duplicates = inactive_duplicates = 0
    for candidate in candidates:
        sample = candidate.sample
        code, tx_date = sample.source_journal_code, sample.transaction_date
        existing = by_hash.get(candidate.content_hash)
        conflict = any(
            _date_conflicts(prior.transaction_date, tx_date) and prior.content_hash != candidate.content_hash
            and (prior.status == "ACTIVE" or prior.transaction_date != tx_date)
            for prior in by_code.get(code, ())
        ) or any(_date_conflicts(other, tx_date) for other in new_identities.get(code, ()))
        if existing is not None and existing.source_journal_code == code:
            conflict = False
        if conflict:
            decision, prior_id = "conflict", None
            errors.append(ImportIssue(
                row=candidate.row, group=code, field="journal_code",
                message="Kode dan tanggal bertabrakan dengan referensi lain. Periksa tanggal atau nonaktifkan versi lama.",
            ))
        elif existing is not None or candidate.content_hash in seen_hashes:
            prior_id = existing.id if existing is not None else None
            decision = "inactive_duplicate" if existing is not None and existing.status == "INACTIVE" else "duplicate"
            active_duplicates += int(decision == "duplicate")
            inactive_duplicates += int(decision == "inactive_duplicate")
        else:
            decision, prior_id = "insert", None
            new.append(candidate)
            seen_hashes.add(candidate.content_hash)
            new_identities.setdefault(code, set()).add(tx_date)
        decisions.append((code, tx_date.isoformat() if tx_date else None, candidate.content_hash, candidate.accounts,
                          decision, prior_id))
    return new, decisions, errors, active_duplicates, inactive_duplicates


def _preview(
    db: Session, branch_id: int, content: bytes, sheet: importer.Sheet,
    parsed: tuple[list[importer.ParsedGroup], list[ImportIssue], int] | None, *, current: bool = False,
) -> tuple[ImportPreview, list[_Candidate]]:
    sample_rows = [
        ["[Formula]" if cell is importer._FORMULA else importer._string(cell)[:240] for cell in values]
        for _, values in sheet.rows[:_PREVIEW_SAMPLE_COUNT]
    ]
    preview = ImportPreview(
        filename=sheet.filename, sheets=sheet.sheets, options=sheet.options, headers=sheet.headers,
        suggested_mapping=sheet.suggested, required_fields=list(importer.REQUIRED),
        total_rows=len(sheet.rows), sample_rows=sample_rows,
    )
    if parsed is None:
        return preview, []
    groups, errors, ungrouped = parsed
    candidates, invalid_errors, warnings, invalid = _resolve_groups(db, branch_id, groups, current=current)
    new, decisions, conflicts, duplicates, inactive_duplicates = _import_decisions(db, branch_id, candidates, current=current)
    preview.total_groups = len(groups) + ungrouped
    preview.valid = len(new)
    preview.invalid = invalid + ungrouped
    preview.conflicts = len(conflicts)
    preview.duplicates = duplicates
    preview.inactive_duplicates = inactive_duplicates
    preview.errors = [*errors, *invalid_errors, *conflicts][:importer.MAX_ISSUES]
    preview.warnings = warnings[:importer.MAX_ISSUES]
    preview.examples = [candidate.sample for candidate in candidates[:3]]
    if not preview.errors and candidates:
        preview.fingerprint = _hash([
            branch_id, sha256(content).hexdigest(), sheet.filename, sheet.options.model_dump(mode="json"), decisions,
        ])
    return preview, new


def preview_import(db: Session, actor: User, filename: str, content: bytes, options: ImportOptions) -> ImportPreview:
    started = perf_counter()
    branch_id = actor.branch_id
    verify_accountant(db, actor.id, branch_id)
    sheet = importer.inspect_file(filename, content, options)
    parsed = importer.parse_groups(sheet) if options.mapping is not None else None
    preview, _ = _preview(db, branch_id, content, sheet, parsed)
    logger.info("journal_reference.preview actor_id=%s branch_id=%s groups=%s invalid=%s conflicts=%s duration_ms=%.2f",
                actor.id, branch_id, preview.total_groups, preview.invalid, preview.conflicts, (perf_counter() - started) * 1000)
    return preview


def commit_import(
    db: Session, actor: User, filename: str, content: bytes, options: ImportOptions, expected_fingerprint: str,
) -> ImportResult:
    started = perf_counter()
    if options.mapping is None:
        raise importer.ImportFileError("Mapping final wajib diisi.", field="mapping")
    sheet = importer.inspect_file(filename, content, options)
    parsed = importer.parse_groups(sheet)
    try:
        branch = lock_accountant_branch(db, actor)
        branch_id, actor_id = branch.id, actor.id
        preview, new = _preview(db, branch_id, content, sheet, parsed, current=True)
        if preview.fingerprint is None or preview.fingerprint != expected_fingerprint:
            raise HTTPException(409, detail={
                "code": "stale_preview",
                "message": "File, CoA, atau hasil impor berubah. Ulangi preview; hasil yang sudah tersimpan akan tampil sebagai duplikat.",
                "preview": preview.model_dump(mode="json", by_alias=True, exclude={"sample_rows", "examples"}),
            })
        db.add_all(_REF(
            branch_id=branch_id, source_journal_code=item.sample.source_journal_code,
            transaction_date=item.sample.transaction_date, description=item.sample.description,
            lines=[line.model_dump(mode="json") for line in item.sample.lines], content_hash=item.content_hash,
            source_filename=sheet.filename, source_sheet=sheet.options.sheet, status="ACTIVE", created_by=actor_id,
        ) for item in new)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        logger.warning("journal_reference.import outcome=integrity_conflict")
        raise HTTPException(409, "Data referensi berbenturan. Ulangi preview.") from exc
    except Exception:
        db.rollback()
        raise
    logger.info("journal_reference.import actor_id=%s branch_id=%s inserted=%s skipped=%s duration_ms=%.2f",
                actor_id, branch_id, len(new), preview.duplicates + preview.inactive_duplicates,
                (perf_counter() - started) * 1000)
    return ImportResult(inserted=len(new), skipped=preview.duplicates + preview.inactive_duplicates,
                        inactive_duplicates=preview.inactive_duplicates)


def list_references(db: Session, actor: User, query: ReferenceQuery) -> ReferencePage:
    scope = resolve_branch(db, actor, query.branch_id, allow_all=True)
    admin = actor.role == UserRole.ADMIN
    conditions = [branch_condition(_REF.branch_id, scope)]
    if query.status:
        conditions.append(_REF.status == query.status)
    if query.date_from:
        conditions.append(_REF.transaction_date >= query.date_from)
    if query.date_to:
        conditions.append(_REF.transaction_date <= query.date_to)
    if query.search:
        search_columns = [_REF.source_journal_code, _REF.source_filename]
        if not admin:
            search_columns.append(_REF.description)
        conditions.append(or_(*(column.icontains(query.search, autoescape=True) for column in search_columns)))
    total = db.scalar(select(func.count()).select_from(_REF).where(*conditions)) or 0
    schema = ReferenceMetadata if admin else ReferenceSummary
    columns = [getattr(_REF, name) for name in schema.model_fields]
    rows = db.execute(select(*columns).where(*conditions).order_by(_REF.id.desc())
                      .offset((query.page - 1) * query.page_size).limit(query.page_size)).mappings()
    return ReferencePage(items=[schema.model_validate(row) for row in rows],
                         total=total, page=query.page, page_size=query.page_size)


def _owned(db: Session, branch_id: int, reference_id: int, *, lock: bool = False) -> JournalReference:
    stmt = select(_REF).where(_REF.branch_id == branch_id, _REF.id == reference_id)
    row = db.scalar(stmt.with_for_update() if lock else stmt)
    if row is None:
        raise HTTPException(404, "Referensi jurnal tidak ditemukan.")
    return row


def _detail(db: Session, row: JournalReference) -> ReferenceDetail:
    accounts = accounts_by_id(db, row.branch_id, line_account_ids(row.lines))
    lines = []
    for line in row.lines:
        account = accounts.get(line["account_id"])
        lines.append(ReferenceDetailLine(
            **line, current_account_code=account.kode_akun if account else None,
            current_account_name=account.nama_akun if account else None,
            account_active=bool(account and account.status == AccountStatus.ACTIVE),
        ))
    return ReferenceDetail(
        **ReferenceSummary.model_validate(row).model_dump(), lines=lines,
        accounts_valid=eligible_accounts(row.lines, accounts) is not None,
    )


def get_reference(db: Session, actor: User, reference_id: int) -> ReferenceDetail:
    verify_accountant(db, actor.id, actor.branch_id)
    return _detail(db, _owned(db, actor.branch_id, reference_id))


def change_status(db: Session, actor: User, reference_id: int, payload: StatusUpdate) -> ReferenceDetail:
    changed = False
    try:
        branch = lock_accountant_branch(db, actor)
        row = _owned(db, branch.id, reference_id, lock=True)
        if row.status != payload.status:
            if payload.status == "ACTIVE":
                accounts = accounts_by_id(db, branch.id, line_account_ids(row.lines), current=True)
                if eligible_accounts(row.lines, accounts) is None:
                    raise HTTPException(409, "Seluruh akun referensi harus aktif pada cabang ini sebelum diaktifkan.")
                condition = _REF.transaction_date.is_(None) | (_REF.transaction_date == row.transaction_date)
                if row.transaction_date is None:
                    condition = True
                if db.scalar(select(_REF.id).where(
                    _REF.branch_id == branch.id, _REF.id != row.id, _REF.status == "ACTIVE",
                    _REF.source_journal_code == row.source_journal_code, condition,
                ).limit(1).with_for_update(read=True)) is not None:
                    raise HTTPException(409, "Versi referensi lain dengan identitas sumber yang sama masih aktif.")
            row.status = payload.status
            row.updated_by = actor.id
            changed = True
        db.commit()
    except Exception:
        db.rollback()
        raise
    if changed:
        audit_user_event("journal_reference.status_changed", actor_id=actor.id, target_id=reference_id, outcome="success")
    return _detail(db, row)
