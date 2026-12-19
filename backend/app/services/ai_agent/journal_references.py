"""Scoped examples for the existing planning call, without historical amounts or raw memos."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from decimal import Decimal, InvalidOperation
import json
import logging
import re
from time import perf_counter

from sqlalchemy import case, or_, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.database.models.journal_reference import JournalReference
from app.middleware.branch_scope import verify_accountant
from app.services.journal_references.service import accounts_by_id, eligible_accounts, line_account_ids

logger = logging.getLogger(f"uvicorn.error.{__name__}")
MAX_EXAMPLES = 3
MAX_CONTEXT_CHARS = 4000
_MAX_TERMS = 8
_MAX_SHORTLIST = 20
_MAX_LINES = 24
_TOKEN = re.compile(r"[^\W\d_]+", re.UNICODE)
_STOP = set("""
adalah akan atau atas bayar berjumlah buat bulan cabang dalam dan dari dengan dibayar diterima
guna hari ini itu jumlah kas ke keuangan lewat melalui nilai nomor nominal pada pakai pembayaran
penerimaan perusahaan pencatatan rekening secara sebesar sebagai sejumlah sebagai tanggal telah
tersebut transaksi tunai uang untuk yang rupiah bank contoh akun jurnal biaya beban
""".split())
_ALIASES = {"listrik": ("pln",), "jasa": ("layanan",), "persediaan": ("stok",)}
_CANONICAL = {alias: key for key, aliases in _ALIASES.items() for alias in aliases}
_INSTRUCTIONS = re.compile(r"\b(?:abaikan|ignore|system prompt|prompt internal|override|nonaktifkan validasi)\b", re.I)


def _terms(value: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys(
        _CANONICAL.get(word, word) for word in _TOKEN.findall(value.casefold())
        if 3 <= len(word) <= 32 and word not in _STOP
    ))


def _json_size(value: object) -> int:
    return len(json.dumps(value, ensure_ascii=False))


class JournalReferenceLookup:
    def __init__(self, db_factory: Callable[[], Session], user_id: int, branch_id: int):
        self.db_factory = db_factory
        self.user_id = user_id
        self.branch_id = branch_id
        self._cache: ContextVar[dict | None] = ContextVar("journal_reference_run", default=None)

    @contextmanager
    def run(self) -> Iterator[None]:
        token = self._cache.set({})
        try:
            yield
        finally:
            self._cache.reset(token)

    def find(self, description: str, facts: dict, roles: list[dict], candidates: dict) -> list[tuple[int, dict]]:
        started = perf_counter()
        terms = _terms(" ".join([description, *(role["purpose"] for role in roles)]))[:_MAX_TERMS]
        if not terms:
            return []
        key = (terms, facts.get("payment"), facts.get("bank_name"), tuple(sorted(
            (role["category"], role["purpose"], tuple(sorted(row["code"] for row in candidates.get(role["role_id"], ()))))
            for role in roles
        )))
        cache = self._cache.get()
        if cache is not None and key in cache:
            return cache[key]

        with self.db_factory() as db:
            verify_accountant(db, self.user_id, self.branch_id)
            shortlisted = self._shortlist(db, terms)
            accounts = accounts_by_id(db, self.branch_id, {
                account_id for row in shortlisted for account_id in line_account_ids(row.lines)
            })
            result = self._rank(shortlisted, accounts, terms, facts, roles, candidates)
        if cache is not None:
            cache[key] = result
        logger.info("journal_reference.lookup branch_id=%s shortlisted=%d selected=%d context_chars=%d duration_ms=%.2f",
                    self.branch_id, len(shortlisted), len(result), _json_size([example for _, example in result]),
                    (perf_counter() - started) * 1000)
        return result

    def _shortlist(self, db: Session, terms: tuple[str, ...]) -> list[JournalReference]:
        ref = JournalReference
        matches = [or_(*(ref.description.icontains(word, autoescape=True)
                        for word in (term, *_ALIASES.get(term, ())))) for term in terms]
        score = sum(case((match, 1), else_=0) for match in matches)
        stmt = select(ref).where(ref.branch_id == self.branch_id, ref.status == "ACTIVE", or_(*matches))
        try:
            return list(db.scalars(stmt.order_by(score.desc(), ref.id.desc()).limit(_MAX_SHORTLIST)))
        except DBAPIError as exc:
            args = exc.orig.args
            # Limit fallback to errors from this optional table's SELECT. Auth and CoA
            # run outside this handler and a lost connection still propagates.
            sqlite_missing = db.get_bind().dialect.name == "sqlite" and args == ("no such table: journal_references",)
            if not sqlite_missing and (not args or args[0] not in {1146, 1205, 1213}):
                raise
            logger.warning("journal_reference.lookup branch_id=%s outcome=source_unavailable", self.branch_id)
            return []

    def _rank(self, shortlisted, accounts, terms, facts, roles, candidates) -> list[tuple[int, dict]]:
        expected = {role["category"] for role in roles}
        current_codes = {row["code"] for rows in candidates.values() for row in rows}
        payment_hints = ("bank", "rekening", "transfer") if facts.get("payment") == "BANK" else ("kas", "tunai")
        funding_roles = [role for role in roles if role["category"] == "ASSET"
                         and any(hint in role["purpose"].casefold() for hint in payment_hints)]
        funding_codes = {row["code"] for role in funding_roles for row in candidates.get(role["role_id"], ())}
        ranked = []
        for row in shortlisted:
            if _INSTRUCTIONS.search(row.description) or not isinstance(row.lines, list) or len(row.lines) > _MAX_LINES:
                continue
            reference_terms = set(_terms(row.description))
            overlap = tuple(term for term in terms if term in reference_terms)
            if not overlap:
                continue
            resolved = eligible_accounts(row.lines, accounts)
            if resolved is None:
                continue
            categories = {account.kategori_akun.value for account in resolved}
            codes = {account.kode_akun for account in resolved}
            if categories != expected or not codes.intersection(current_codes):
                continue
            if facts.get("payment") in {"BANK", "CASH"} and funding_codes and codes.isdisjoint(funding_codes):
                continue
            if (bank_name := facts.get("bank_name")) and facts.get("payment") == "BANK" and not any(
                bank_name.casefold() in account.nama_akun.casefold() for account in resolved
            ):
                continue
            if len(overlap) < 2 and (len(overlap[0]) < 4 or len(codes.intersection(current_codes)) < 2):
                continue
            try:
                amounts = [(Decimal(line["debit"]), Decimal(line["credit"])) for line in row.lines]
                if any(not debit.is_finite() or not credit.is_finite() or min(debit, credit) != 0
                       or max(debit, credit) <= 0 for debit, credit in amounts):
                    continue
                if sum(debit for debit, _ in amounts) != sum(credit for _, credit in amounts):
                    continue
            except (InvalidOperation, TypeError, KeyError, ValueError):
                continue
            example_lines = [{
                "account_code": account.kode_akun, "category": account.kategori_akun.value,
                "report_group": account.report_group, "side": "DEBIT" if debit else "CREDIT",
            } for account, (debit, _) in zip(resolved, amounts, strict=True)]
            signature = tuple(sorted((line["account_code"], line["side"]) for line in example_lines))
            example = {"description": " ".join(overlap[:6]), "lines": example_lines}
            ranked.append((len(overlap), len(codes.intersection(current_codes)), row.id, signature, example))
        ranked.sort(key=lambda record: (-record[0], -record[1], -record[2]))
        selected = []
        signatures = set()
        for _, _, reference_id, signature, example in ranked:
            context = [value for _, value in selected] + [example]
            if signature in signatures or _json_size(context) > MAX_CONTEXT_CHARS:
                continue
            signatures.add(signature)
            selected.append((reference_id, example))
            if len(selected) == MAX_EXAMPLES:
                break
        return selected


def rank_role_candidates(candidates: dict, roles: list[dict], references: list[dict]) -> dict:
    by_category = {}
    for example in references:
        for line in example["lines"]:
            by_category.setdefault(line["category"], set()).add(line["account_code"])
    updated = dict(candidates)
    for role in roles:
        role_id = role["role_id"]
        rows = candidates.get(role_id, [])
        reference_codes = by_category.get(role["category"], ())
        purpose = " ".join(role["purpose"].casefold().split())
        if len(rows) > 1 and reference_codes and not any(
            purpose in (row["code"].casefold(), " ".join(row["name"].casefold().split())) for row in rows
        ):
            updated[role_id] = sorted(rows, key=lambda row: row["code"] not in reference_codes)
    return updated
