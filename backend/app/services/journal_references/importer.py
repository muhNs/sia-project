"""Bounded spreadsheet inspection and deterministic parsing for journal references."""

import csv
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
import io
from pathlib import PurePosixPath
import re
from time import perf_counter
from unicodedata import normalize
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from app.services.journal_references.schemas import Column, ImportIssue, ImportOptions
from app.services.journals.schemas import JournalLineInput


MAX_UPLOAD = 5 * 1024 * 1024
MAX_ROWS = 10_001  # Header and 10,000 physical data rows.
MAX_COLUMNS = 50
MAX_GROUPS = 2_000
MAX_LINES = 100
MAX_ISSUES = 50
REQUIRED: tuple[Column, ...] = ("journal_code", "description", "account_code", "debit", "credit")
_ALIASES = {
    "journal_code": ("kode jurnal", "no bukti", "nomor bukti", "no jurnal", "nomor jurnal", "transaction id",
                     "voucher id", "voucher no", "voucher number", "journal code"),
    "description": ("deskripsi", "keterangan", "uraian", "description", "memo"),
    "account_code": ("kode akun", "kode rekening", "account code", "gl code"),
    "debit": ("debit", "debet", "dr"),
    "credit": ("kredit", "credit", "cr"),
    "transaction_date": ("tanggal", "tanggal transaksi", "date", "transaction date"),
    "account_name": ("nama akun", "account name", "nama rekening"),
}
_FIELD_BY_LABEL = {label: key for key, labels in _ALIASES.items() for label in labels}
_FORMULA = object()
_REGIONAL_AMOUNTS = {
    "id-ID": (re.compile(r"(?:\d+|\d{1,3}(?:\.\d{3})+)(?:,\d{1,2})?", re.ASCII), ".", ","),
    "en-US": (re.compile(r"(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{1,2})?", re.ASCII), ",", "."),
}
_AMBIGUOUS_AMOUNT = re.compile(r"[0-9]{1,3}[.,][0-9]{3}\Z")
_LOCAL_DATE = re.compile(r"([0-9]{1,2})([/-])([0-9]{1,2})\2([0-9]{4})\Z")


class ImportFileError(ValueError):
    def __init__(self, message: str, *, status: int = 422, row: int | None = None, field: str = "file"):
        super().__init__(message)
        self.status = status
        self.issue = ImportIssue(row=row, field=field, message=message)


def sanitized_label(value: str, limit: int) -> str:
    clean = "".join(char for char in normalize("NFC", value) if char.isprintable()).strip()
    return clean[:limit]


def filename_label(filename: str) -> str:
    basename = PurePosixPath(filename.replace("\\", "/")).name
    clean = sanitized_label(basename, 1200)
    extension = PurePosixPath(clean).suffix.casefold()
    if extension not in {".csv", ".xlsx"}:
        raise ImportFileError("Gunakan file .csv atau .xlsx.")
    stem = clean[:-len(extension)].lstrip("=+-@").strip()
    return (stem[:255 - len(extension)] or "referensi") + extension


def _label(value: str) -> str:
    return " ".join(re.sub(r"[\W_]+", " ", value.casefold()).split())


def _string(value: object) -> str:
    return "" if value is None else str(value).strip()


def _empty(values: list[object]) -> bool:
    return not any(_string(value) for value in values)


def _cell(values: list[object], position: int) -> object:
    return values[position] if position < len(values) else None


def _limit_row(number: int, values: list[object], deadline: float) -> None:
    if number > MAX_ROWS or len(values) > MAX_COLUMNS or perf_counter() > deadline:
        raise ImportFileError("File melampaui batas baris, kolom atau waktu parsing. Bagi file menjadi bagian lebih kecil.",
                              status=413, row=number)
    if any(isinstance(value, str) and len(value) > 4_000 for value in values):
        raise ImportFileError("Sel melebihi 4.000 karakter.", status=413, row=number)


def _headers(rows: list[tuple[int, list[object]]], header_row: int | None):
    return next(((number, values) for number, values in rows if not _empty(values)
                 and (header_row is None or number == header_row)), None)


def _csv(content: bytes, options: ImportOptions, deadline: float):
    if options.sheet:
        raise ImportFileError("CSV tidak memiliki worksheet.")
    try:
        decoded = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ImportFileError("CSV harus berformat UTF-8.") from exc
    if "\x00" in decoded or content.startswith(b"PK\x03\x04"):
        raise ImportFileError("Isi file tidak sesuai format CSV.")

    choices = []
    for delimiter in ([options.delimiter] if options.delimiter else [",", ";"]):
        reader = csv.reader(io.StringIO(decoded, newline=""), delimiter=delimiter, strict=True)
        rows: list[tuple[int, list[object]]] = []
        error = None
        try:
            while True:
                number = reader.line_num + 1
                values = next(reader, None)
                if values is None:
                    break
                rows.append((number, values))
                _limit_row(reader.line_num, values, deadline)
        except csv.Error:
            error = ImportFileError("Kutipan atau struktur CSV tidak valid.", row=number)
        except ImportFileError as exc:
            error = exc
        header = _headers(rows, options.header_row)
        fields = header[1] if header else []
        score = len({_FIELD_BY_LABEL[_label(_string(value))] for value in fields
                     if _label(_string(value)) in _FIELD_BY_LABEL})
        choices.append(((score, len(fields) >= len(REQUIRED)), rows, delimiter, error))
    choices.sort(key=lambda item: item[0], reverse=True)
    best_score, rows, delimiter, error = choices[0]
    if len(choices) > 1 and (best_score == choices[1][0] or not any(best_score)):
        if error and all(choice[-1] for choice in choices):
            raise error
        raise ImportFileError("Pemisah CSV belum jelas. Pilih koma atau titik koma.", field="delimiter")
    if error:
        raise error
    return rows, [], None, delimiter


def _xlsx(content: bytes, options: ImportOptions, deadline: float):
    if options.delimiter:
        raise ImportFileError("Pemisah CSV tidak berlaku untuk XLSX.", field="delimiter")
    if not content.startswith(b"PK\x03\x04"):
        raise ImportFileError("Isi file tidak sesuai format XLSX.")
    try:
        with ZipFile(io.BytesIO(content)) as archive:
            entries = archive.infolist()
            if (len(entries) > 150 or sum(item.file_size for item in entries) > 32 * 1024 * 1024
                    or any(item.file_size > 16 * 1024 * 1024 for item in entries)):
                raise ImportFileError("Arsip XLSX melebihi batas setelah dekompresi.", status=413)
            for entry in entries:
                if entry.flag_bits & 1 or "vbaproject" in entry.filename.casefold():
                    raise ImportFileError("XLSX dengan enkripsi atau macro tidak didukung.")
                if entry.filename.casefold().endswith((".xml", ".rels")):
                    raw = archive.read(entry)
                    if b"\x00" in raw or re.search(rb"<!\s*(?:DOCTYPE|ENTITY)\b", raw, re.I):
                        raise ImportFileError("XLSX mengandung deklarasi XML yang tidak didukung.")
            workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=False, keep_links=False)
            try:
                visible = {sheet.title: sheet for sheet in workbook.worksheets if sheet.sheet_state == "visible"}
                if not visible or len(workbook.sheetnames) > 30:
                    raise ImportFileError("XLSX harus memiliki 1 sampai 30 worksheet dan setidaknya satu sheet terlihat.")
                selected = options.sheet or next(iter(visible))
                if selected not in visible:
                    raise ImportFileError("Worksheet tidak tersedia.", field="sheet")
                sheet = visible[selected]
                if re.search(rb"<(?:[\w.-]+:)?mergeCell\b", archive.read(sheet._worksheet_path)):
                    raise ImportFileError("Ratakan sel gabungan di worksheet sebelum impor.", field="sheet")
                if (sheet.max_row or 0) > MAX_ROWS or (sheet.max_column or 0) > MAX_COLUMNS:
                    raise ImportFileError("Worksheet melampaui batas baris atau kolom.", status=413)
                sheet.reset_dimensions()
                rows = []
                for number, cells in enumerate(sheet.iter_rows(), start=1):
                    values = [_FORMULA if cell.data_type == "f" else cell.value for cell in cells]
                    _limit_row(number, values, deadline)
                    rows.append((number, values))
                return rows, list(visible), selected, None
            finally:
                workbook.close()
    except ImportFileError:
        raise
    except (BadZipFile, InvalidFileException, OSError, ValueError, IndexError, KeyError, ParseError, RuntimeError) as exc:
        raise ImportFileError("File XLSX rusak atau strukturnya tidak didukung.") from exc


@dataclass
class Sheet:
    filename: str
    sheets: list[str]
    options: ImportOptions
    headers: list[str]
    rows: list[tuple[int, list[object]]]
    suggested: dict[Column, int]


def inspect_file(filename: str, content: bytes, options: ImportOptions) -> Sheet:
    if len(content) > MAX_UPLOAD:
        raise ImportFileError("Ukuran file melebihi 5 MB.", status=413)
    filename = filename_label(filename)
    reader = _xlsx if filename.endswith(".xlsx") else _csv
    rows, sheets, selected, delimiter = reader(content, options, perf_counter() + 12)
    header = _headers(rows, options.header_row)
    if header is None:
        raise ImportFileError("Pilih baris header yang berisi nama kolom.", field="headerRow")
    header_row, cells = header
    if _FORMULA in cells:
        raise ImportFileError("Header harus berisi label teks, bukan formula.", row=header_row)
    labels = [_string(cell) for cell in cells]
    positions: dict[Column, list[int]] = {}
    for index, label in enumerate(labels):
        if field := _FIELD_BY_LABEL.get(_label(label)):
            positions.setdefault(field, []).append(index)
    suggested = {key: indexes[0] for key, indexes in positions.items() if len(indexes) == 1}
    resolved = options.model_copy(update={"sheet": selected, "header_row": header_row, "delimiter": delimiter})
    data = [(number, values) for number, values in rows if number > header_row and not _empty(values)]
    return Sheet(filename, sheets, resolved, labels, data, suggested)


def _code(value: object, maximum: int) -> str:
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise ValueError("Kode wajib berupa teks atau bilangan bulat.")
    if isinstance(value, float):
        if not value.is_integer():
            raise ValueError("Kode numerik harus berupa bilangan bulat.")
        value = int(value)
    code = normalize("NFC", str(value).strip())
    if not code or len(code) > maximum or not code.isprintable():
        raise ValueError(f"Kode wajib diisi dan maksimal {maximum} karakter.")
    return code


def _date(value: object, style: str) -> date | None:
    if not _string(value):
        return None
    if isinstance(value, datetime):
        if value.time().isoformat() != "00:00:00":
            raise ValueError("Gunakan tanggal tanpa jam.")
        value = value.date()
    if isinstance(value, date):
        result = value
    elif re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", str(value).strip()):
        result = date.fromisoformat(str(value).strip())
    elif style != "ISO" and (match := _LOCAL_DATE.fullmatch(str(value).strip())):
        first, second, year = (int(match[index]) for index in (1, 3, 4))
        if style == "auto" and first != second and first <= 12 and second <= 12:
            raise ValueError("Tanggal ambigu. Pilih opsi DMY atau MDY.")
        day, month = (second, first) if style == "MDY" or style == "auto" and second > 12 else (first, second)
        result = date(year, month, day)
    else:
        raise ValueError("Gunakan tanggal ISO atau pilih format lokal yang sesuai.")
    if result.year < 1000:
        raise ValueError("Tanggal historis tidak dapat disimpan.")
    return result


def _amount(value: object, style: str) -> str:
    if not _string(value):
        return "0.00"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        cleaned = format(Decimal(str(value)), "f")
    else:
        cleaned = _string(value)
        if style == "auto":
            if _AMBIGUOUS_AMOUNT.fullmatch(cleaned):
                raise ValueError("Nominal ambigu. Pilih format angka Indonesia atau Inggris.")
            style = "id-ID" if _REGIONAL_AMOUNTS["id-ID"][0].fullmatch(cleaned) else "en-US"
        pattern, separator, decimal_point = _REGIONAL_AMOUNTS[style]
        if not pattern.fullmatch(cleaned):
            raise ValueError("Nominal tidak sesuai format angka yang dipilih.")
        cleaned = cleaned.replace(separator, "").replace(decimal_point, ".")
    if re.fullmatch(r"[0-9]+(\.[0-9]{1,2})?", cleaned):
        integer, dot, fractional = cleaned.partition(".")
        cleaned = (integer.lstrip("0") or "0") + dot + fractional
    return JournalLineInput.validate_amount(cleaned)


@dataclass
class ParsedRow:
    number: int
    transaction_date: date | None
    description: str
    line: JournalLineInput | None
    account_name: str
    issues: list[ImportIssue]
    numeric_codes: tuple[str, ...]


@dataclass
class ParsedGroup:
    code: str
    transaction_date: date | None
    description: str
    rows: list[ParsedRow]
    issues: list[ImportIssue] = field(default_factory=list)


def parse_groups(sheet: Sheet) -> tuple[list[ParsedGroup], list[ImportIssue], int]:
    columns = sheet.options.mapping or {}
    if missing := set(REQUIRED) - columns.keys():
        raise ImportFileError("Petakan kolom wajib: " + ", ".join(sorted(missing)) + ".", field="mapping")
    indexes = tuple(columns.values())
    if len(set(indexes)) != len(indexes) or max(indexes) >= len(sheet.headers):
        raise ImportFileError("Indeks kolom harus unik dan berada dalam header.", field="mapping")
    if not sheet.rows:
        raise ImportFileError("File tidak berisi baris jurnal.")

    if sheet.options.number_format == "auto":
        evidence = {
            styles[0]
            for _, values in sheet.rows for col in ("debit", "credit")
            if isinstance((value := _cell(values, columns[col])), str)
            and not _AMBIGUOUS_AMOUNT.fullmatch(value.strip())
            and len(styles := [key for key, (pattern, _, _) in _REGIONAL_AMOUNTS.items()
                               if pattern.fullmatch(value.strip())]) == 1
        }
        if len(evidence) > 1:
            raise ImportFileError("File mencampur format nominal Indonesia dan Inggris.", field="numberFormat")
        if evidence:
            sheet.options = sheet.options.model_copy(update={"number_format": evidence.pop()})

    sources: dict[str, list[ParsedRow]] = {}
    errors: list[ImportIssue] = []
    ungrouped = 0
    for number, values in sheet.rows:
        mapped = {key: _cell(values, index) for key, index in columns.items()}
        try:
            if mapped["journal_code"] is _FORMULA:
                raise ValueError("Salin hasil formula sebagai nilai sebelum impor.")
            code = _code(mapped["journal_code"], 120).upper()
            if len(code) > 120:
                raise ValueError("Kode jurnal terlalu panjang setelah normalisasi.")
        except ValueError as exc:
            errors.append(ImportIssue(row=number, field="journal_code", message=str(exc)))
            ungrouped += 1
            continue
        issues: list[ImportIssue] = []
        if any(_string(value) for value in values[len(sheet.headers):]):
            issues.append(ImportIssue(row=number, group=code, field="file", message="Data melebihi kolom header."))
        for key, value in list(mapped.items()):
            if value is _FORMULA:
                issues.append(ImportIssue(row=number, group=code, field=key,
                                          message="Salin hasil formula sebagai nilai sebelum impor."))
                mapped[key] = None
        tx_date = None
        try:
            tx_date = _date(mapped.get("transaction_date"), sheet.options.date_format)
        except ValueError as exc:
            issues.append(ImportIssue(row=number, group=code, field="transaction_date", message=str(exc)))
        description = _string(mapped["description"])
        if not isinstance(mapped["description"], (str, type(None))) or len(description) > 2000:
            issues.append(ImportIssue(row=number, group=code, field="description",
                                      message="Deskripsi harus berupa teks maksimal 2.000 karakter."))
        fields = {}
        for key, decoder in (
            ("account_code", lambda value: _code(value, 20)),
            ("debit", lambda value: _amount(value, sheet.options.number_format)),
            ("credit", lambda value: _amount(value, sheet.options.number_format)),
        ):
            try:
                fields[key] = decoder(mapped[key])
            except ValueError as exc:
                issues.append(ImportIssue(row=number, group=code, field=key, message=str(exc)))
        line = JournalLineInput(**fields) if not issues else None
        sources.setdefault(code, []).append(
            ParsedRow(number, tx_date, description, line, _string(mapped.get("account_name")), issues,
                      tuple(key for key in ("journal_code", "account_code") if type(mapped[key]) in (int, float)))
        )
    groups = []
    for code, rows in sources.items():
        dates = {row.transaction_date for row in rows if row.transaction_date}
        by_date: dict[date | None, list[ParsedRow]] = {}
        for row in rows:
            tx_date = row.transaction_date
            if tx_date is None and len(dates) > 1:
                errors.extend(row.issues)
                errors.append(ImportIssue(row=row.number, group=code, field="transaction_date",
                                          message="Kode dipakai untuk beberapa tanggal. Isi tanggal pada baris ini."))
                ungrouped += 1
                continue
            by_date.setdefault(tx_date or next(iter(dates), None), []).append(row)
        for tx_date, journal_rows in by_date.items():
            descriptions = [row.description for row in journal_rows if row.description]
            description = descriptions[0] if descriptions else ""
            problems = [issue for row in journal_rows for issue in row.issues]
            if len({canonical_description(value) for value in descriptions}) != 1 or not any(c.isalpha() for c in description):
                problems.append(ImportIssue(row=journal_rows[0].number, group=code, field="description",
                                            message="Deskripsi wajib bermakna dan konsisten dalam satu jurnal."))
            if not 2 <= len(journal_rows) <= MAX_LINES:
                problems.append(ImportIssue(row=journal_rows[0].number, group=code, field="lines",
                                            message="Satu referensi harus berisi 2 sampai 100 baris akun."))
            groups.append(ParsedGroup(code, tx_date, description, journal_rows, problems))
    if len(groups) > MAX_GROUPS:
        raise ImportFileError("Impor dibatasi hingga 2.000 jurnal per file.", status=413)
    return groups, errors, ungrouped


def canonical_description(value: str) -> str:
    return " ".join(normalize("NFC", value).casefold().split())
