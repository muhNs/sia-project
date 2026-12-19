"""Parse and atomically import Chart of Accounts files."""

import csv
import io
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.report_groups import parse_report_group_label
from app.database.models.account import Account
from app.database.models.user import User
from app.middleware.branch_scope import lock_accountant_branch
from app.database.models.enums import AccountCategory, AccountStatus, NormalBalance
from app.services.coa.schemas import AccountImportResponse, AccountInput

_HEADERS = {
    "type": "TYPE",
    "kategori akun": "TYPE",
    "tipe akun": "TYPE",
    "kode": "KODE",
    "kode akun": "KODE",
    "akun": "AKUN",
    "nama akun": "AKUN",
    "report_group": "REPORT_GROUP",
    "report group": "REPORT_GROUP",
    "grup laporan": "REPORT_GROUP",
    "subkategori": "SUBKATEGORI",
    "subkategori akun": "SUBKATEGORI",
}
_CATEGORIES = {
    "aset": AccountCategory.ASSET,
    "liabilitas": AccountCategory.LIABILITY,
    "ekuitas": AccountCategory.EQUITY,
    "income": AccountCategory.REVENUE,
    "pendapatan": AccountCategory.REVENUE,
    "cost": AccountCategory.EXPENSE,
    "beban": AccountCategory.EXPENSE,
    "biaya": AccountCategory.EXPENSE,
}
_DEFAULT_BALANCE = {
    AccountCategory.ASSET: NormalBalance.DEBIT,
    AccountCategory.LIABILITY: NormalBalance.CREDIT,
    AccountCategory.EQUITY: NormalBalance.CREDIT,
    AccountCategory.REVENUE: NormalBalance.CREDIT,
    AccountCategory.EXPENSE: NormalBalance.DEBIT,
}
_INPUT_FIELDS = {
    "kode_akun": "KODE", "nama_akun": "AKUN", "kategori_akun": "TYPE",
    "report_group": "REPORT_GROUP", "subkategori_akun": "SUBKATEGORI",
}


def _problem(row: int | None, field: str, message: str) -> dict[str, object]:
    return {"row": row, "field": field, "message": message}


class AccountImportError(Exception):
    def __init__(self, status_code: int, errors: list[dict[str, object]]):
        self.status_code = status_code
        self.errors = errors
        super().__init__(str(errors))


@dataclass(frozen=True)
class _Record:
    row: int
    payload: AccountInput


def _code_key(value: str) -> str:
    # Match the usual case/accent-insensitive MySQL account-key collation.
    decomposed = unicodedata.normalize("NFKD", value.rstrip(" ").casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _csv_rows(content: bytes) -> list[tuple[int, list[object]]]:
    try:
        decoded = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AccountImportError(422, [_problem(None, "file", "CSV harus berformat UTF-8.")]) from exc
    candidates: list[tuple[int, list[tuple[int, list[object]]]]] = []
    parse_errors: list[tuple[int, AccountImportError]] = []
    for delimiter in (",", ";"):
        reader = csv.reader(io.StringIO(decoded, newline=""), delimiter=delimiter, strict=True)
        rows: list[tuple[int, list[object]]] = []
        try:
            while True:
                start = reader.line_num + 1
                try:
                    values = next(reader)
                except StopIteration:
                    break
                rows.append((start, values))
        except csv.Error as exc:
            header = next((values for _, values in rows if not _empty(values)), [])
            score = sum(_HEADERS.get(str(value).strip().casefold()) is not None for value in header)
            parse_errors.append((score, AccountImportError(
                422, [_problem(start, "file", f"CSV tidak valid: {exc}")]
            )))
            continue
        header = next((values for _, values in rows if not _empty(values)), [])
        score = sum(_HEADERS.get(str(value).strip().casefold()) is not None for value in header)
        candidates.append((score, rows))
    best_candidate = max(candidates, key=lambda candidate: candidate[0]) if candidates else None
    best_error = max(parse_errors, key=lambda item: item[0]) if parse_errors else None
    if best_error and (best_candidate is None or best_error[0] > best_candidate[0]):
        raise best_error[1]
    if best_candidate:
        return best_candidate[1]
    return []


def _xlsx_rows(content: bytes) -> list[tuple[int, list[object]]]:
    try:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        try:
            return [(row_number, list(values)) for row_number, values in enumerate(
                workbook.worksheets[0].iter_rows(values_only=True), start=1
            )]
        finally:
            workbook.close()
    except (BadZipFile, InvalidFileException, OSError, ValueError, IndexError, KeyError, ParseError) as exc:
        raise AccountImportError(422, [_problem(None, "file", "File Excel tidak valid.")]) from exc


def _empty(values: list[object]) -> bool:
    return all(value is None or str(value).strip() == "" for value in values)


def _code(value: object, row: int) -> str:
    if isinstance(value, bool):
        raise AccountImportError(422, [_problem(row, "KODE", "Kode akun harus berupa teks atau bilangan bulat.")])
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if not value.is_integer():
            raise AccountImportError(422, [_problem(row, "KODE", "Kode akun numerik harus bilangan bulat.")])
        return str(int(value))
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    raise AccountImportError(422, [_problem(row, "KODE", "Kode akun harus berupa teks atau bilangan bulat.")])


def _parse(filename: str, content: bytes) -> list[_Record]:
    extension = Path(filename).suffix.casefold()
    if extension == ".csv":
        rows = _csv_rows(content)
    elif extension == ".xlsx":
        rows = _xlsx_rows(content)
    else:
        raise AccountImportError(422, [_problem(None, "file", "Gunakan file .csv atau .xlsx.")])
    filled = [(number, values) for number, values in rows if not _empty(values)]
    if not filled:
        raise AccountImportError(422, [_problem(None, "file", "File tidak berisi data akun.")])
    header_row, header = filled[0]
    positions: dict[str, int] = {}
    problems: list[dict[str, object]] = []
    for index, label in enumerate(header):
        canonical = _HEADERS.get(str(label).strip().casefold())
        if canonical is None:
            continue
        if canonical in positions:
            problems.append(_problem(header_row, canonical, "Header muncul lebih dari sekali."))
        else:
            positions[canonical] = index
    for required in ("TYPE", "KODE", "AKUN", "REPORT_GROUP"):
        if required not in positions:
            message = ("Header REPORT_GROUP wajib diisi dengan kode atau label grup laporan."
                       if required == "REPORT_GROUP" else "Header wajib tidak ditemukan.")
            problems.append(_problem(header_row, required, message))
    if problems:
        raise AccountImportError(422, problems)
    if len(filled) == 1:
        raise AccountImportError(422, [_problem(None, "file", "File tidak berisi data akun.")])

    records: list[_Record] = []
    seen: dict[str, int] = {}
    header_width = max(index for index, value in enumerate(header) if not _empty([value])) + 1
    for row_number, values in filled[1:]:
        def cell(field: str) -> object:
            index = positions[field]
            return values[index] if index < len(values) else None

        if any(not _empty([value]) for value in values[header_width:]):
            problems.append(_problem(row_number, "file", "Jumlah kolom melebihi header."))
        category_label = cell("TYPE")
        category = _CATEGORIES.get(str(category_label).strip().casefold())
        if category is None:
            problems.append(_problem(row_number, "TYPE", "Kategori akun tidak dikenali."))
        try:
            code = _code(cell("KODE"), row_number)
        except AccountImportError as exc:
            problems.extend(exc.errors)
            continue
        name = cell("AKUN")
        if category is None:
            continue
        group_label = cell("REPORT_GROUP")
        report_group = None
        if group_label is None or not str(group_label).strip():
            problems.append(_problem(row_number, "REPORT_GROUP", "Report Group wajib diisi."))
        else:
            try:
                report_group = parse_report_group_label(category, str(group_label))
            except ValueError as exc:
                problems.append(_problem(row_number, "REPORT_GROUP", str(exc)))
        balance = _DEFAULT_BALANCE[category]
        if category == AccountCategory.EQUITY and isinstance(name, str) and re.search(r"(?<!\w)prive(?!\w)", name, re.IGNORECASE):
            balance = NormalBalance.DEBIT
        try:
            values_to_validate = {
                "kode_akun": code,
                "nama_akun": name if name is not None else "",
                "kategori_akun": category,
                "report_group": report_group,
                "saldo_normal": balance,
                "status": AccountStatus.ACTIVE,
            }
            if "SUBKATEGORI" in positions:
                subcategory = cell("SUBKATEGORI")
                values_to_validate["subkategori_akun"] = None if _empty([subcategory]) else subcategory
            payload = AccountInput.model_validate(values_to_validate)
        except ValidationError as exc:
            for error in exc.errors():
                location = error["loc"] or ("report_group",)
                field = _INPUT_FIELDS.get(str(location[0]), "file")
                if field == "REPORT_GROUP" and report_group is None:
                    continue  # Already reported using the import column's message.
                problems.append(_problem(row_number, field, str(error["msg"])))
            continue
        key = _code_key(payload.kode_akun)
        if key in seen:
            problems.append(_problem(row_number, "KODE", f"Kode akun berulang; pertama pada baris {seen[key]}."))
        else:
            seen[key] = row_number
            records.append(_Record(row_number, payload))
    if problems:
        raise AccountImportError(422, problems)
    return records


def _conflicts(db: Session, records: list[_Record], branch_id: int) -> tuple[list[_Record], int, list[dict[str, object]]]:
    new: list[_Record] = []
    skipped = 0
    problems: list[dict[str, object]] = []
    for record in records:
        payload = record.payload
        existing = db.scalar(select(Account).where(
            Account.branch_id == branch_id, Account.kode_akun == payload.kode_akun,
        ).with_for_update())
        if existing is None:
            new.append(record)
        elif (
            _code_key(existing.kode_akun) == _code_key(payload.kode_akun)
            and existing.nama_akun == payload.nama_akun
            and existing.kategori_akun == payload.kategori_akun
            and existing.report_group == payload.report_group
            and ("subkategori_akun" not in payload.model_fields_set
                 or existing.subkategori_akun == payload.subkategori_akun)
            and existing.saldo_normal == payload.saldo_normal
        ):
            skipped += 1
        else:
            problems.append(_problem(record.row, "KODE", "Kode akun sudah ada dengan data berbeda."))
    return new, skipped, problems


def import_accounts(db: Session, filename: str, content: bytes, actor: User) -> AccountImportResponse:
    records = _parse(filename, content)
    try:
        branch_id = lock_accountant_branch(db, actor).id
        new, skipped, conflicts = _conflicts(db, records, branch_id)
        if conflicts:
            raise AccountImportError(409, conflicts)
        db.add_all(Account(branch_id=branch_id, **record.payload.model_dump()) for record in new)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AccountImportError(409, [
            _problem(None, "KODE", "Kode akun berbenturan dengan request lain.")
        ]) from exc
    except Exception:
        db.rollback()
        raise
    return AccountImportResponse(created=len(new), skipped=skipped)
