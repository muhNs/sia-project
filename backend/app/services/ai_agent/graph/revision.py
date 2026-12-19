"""Apply explicit edits to the selected journal proposal."""

from datetime import date
from decimal import Decimal
import re

from app.services.ai_agent.schemas import RevisionIntent, TransactionFacts
from app.services.ai_agent.tools import AccountLookup
from app.services.journals.schemas import JournalDraftPayload


_ORDINALS = ("pertama", "kedua", "ketiga", "keempat", "kelima", "keenam", "ketujuh", "kedelapan", "kesembilan", "kesepuluh")
_MONTHS = ("januari", "februari", "maret", "april", "mei", "juni", "juli", "agustus", "september", "oktober", "november", "desember")
_LABEL = r"(?:[0-9]{1,6}|terakhir|" + "|".join(_ORDINALS) + r"|satu|dua|tiga|empat|lima|enam|tujuh|delapan|sembilan|sepuluh)"
_PREFIX = r"(?:(?:transaksi|jurnal|yang)\s+)?(?:(?:ke|nomor)[ -]*)?[-#]?\s*"
_TARGET = re.compile(r"\b(?:transaksi|jurnal|yang)\s+(?:(?:ke|nomor)[ -]*)?[-#]?\s*(" + _LABEL + r")\b", re.I)
_BARE_TARGET = re.compile(_PREFIX + "(" + _LABEL + r")\b", re.I)
_ADDITIONAL_TARGET = re.compile(r"\s*(?:,\s*(?:dan\s+)?|\bdan\s+)" + _PREFIX + "(" + _LABEL + r")\b", re.I)
_CARDINALS = ("satu", "dua", "tiga", "empat", "lima", "enam", "tujuh", "delapan", "sembilan", "sepuluh")
_AMOUNT = re.compile(r"(?:\brp\s*)?(\d+(?:[.,]\d+)*)(?:\s+(ribu|juta))?\b", re.I)
_DATE = re.compile(r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}\s+(?:" + "|".join(_MONTHS) + r")\s+\d{4})\b", re.I)
_PAYMENT_WORDS = {"BANK": r"\b(?:bank|transfer)\b", "CASH": r"\b(?:kas|tunai)\b",
                  "PAYABLE": r"\b(?:utang|kredit|belum dibayar)\b"}

class UnrecognizedRevision(ValueError):
    pass


def _date_value(text: str) -> str:
    if "-" in text:
        return date.fromisoformat(text).isoformat()
    number, month, year = text.lower().split()
    return date(int(year), _MONTHS.index(month) + 1, int(number)).isoformat()


def preserve_confirmed_facts(previous: dict, revised: TransactionFacts, answer: str) -> dict:
    updated = revised.model_dump(mode="json")
    for field, prior in TransactionFacts.model_validate(previous).model_dump(mode="json").items():
        proposed = updated[field]
        if prior is None or proposed == prior:
            continue
        supported = False
        if proposed is not None and field in {"amount", "cash_amount"}:
            for number, unit in _AMOUNT.findall(answer):
                try:
                    supported |= TransactionFacts(amount=f"{number} {unit}").amount == proposed
                except ValueError:
                    continue
            if field == "amount" and re.search(r"\b(?:cicilan|angsuran|dibayar sebagian)\b", answer, re.I):
                supported = False
        elif proposed is not None and field in {"transaction_date", "payment_date"}:
            for match in _DATE.finditer(answer):
                try:
                    supported |= _date_value(match[0]) == proposed
                except ValueError:
                    continue
        elif field == "payment" and proposed in _PAYMENT_WORDS:
            supported = bool(re.search(_PAYMENT_WORDS[proposed], answer, re.I))
        elif isinstance(proposed, str):
            supported = bool(re.search(r"(?<!\w)" + re.escape(proposed) + r"(?!\w)", answer, re.I))
        if not supported:
            updated[field] = prior
    return updated


def target_positions(text: str, count: int, *, bare: bool = False) -> tuple[list[int], str]:
    """Read target lists without treating a later date or a nominal as a target."""
    match = (_BARE_TARGET.match(text.lstrip()) if bare else _TARGET.search(text))
    if not match:
        return [], text
    source = text.lstrip() if bare else text
    labels = [match[1].casefold()]
    end = match.end()
    while extra := _ADDITIONAL_TARGET.match(source, end):
        labels.append(extra[1].casefold())
        end = extra.end()
    positions = [
        int(label) if label.isdecimal() else count if label == "terakhir"
        else (_ORDINALS if label in _ORDINALS else _CARDINALS).index(label) + 1
        for label in labels
    ]
    return list(dict.fromkeys(positions)), (source[:match.start()] + source[end:]).strip(" .,!?")


def resolve_target(items: list[dict], text: str, explicit_id: str | None, pending_id: str | None) -> str | None:
    matches, remainder = target_positions(text, len(items))
    if len(matches) > 1 or (matches and _TARGET.search(remainder)):
        return None
    if matches:
        index = matches[0]
        if not 1 <= index <= len(items):
            return None
        target_id = items[index - 1]["transaction_id"]
        return target_id if explicit_id in (None, target_id) else None
    if explicit_id:
        return explicit_id
    if pending_id and any(item["transaction_id"] == pending_id for item in items):
        return pending_id
    if len(items) == 1:
        return items[0]["transaction_id"]
    return None


def target_only(text: str) -> bool:
    positions, remainder = target_positions(text.strip(" .,!"), 1, bare=True)
    return bool(positions) and not remainder


def replacement_description(text: str) -> str | None:
    _, remainder = target_positions(text, 1)
    candidate = re.fullmatch(r"(?:tolong\s+)?(?:ubah|ganti|revisi)\s+(?:menjadi|jadi)\s+(.+)", remainder, re.I)
    if candidate and re.search(
        r"\b(?:pinjam(?:an)?|penjualan|pembelian|pendapatan|pelunasan|beban|penerimaan|pembayaran)\b",
        candidate[1], re.I,
    ) and _AMOUNT.search(candidate[1]):
        return candidate[1]
    return None


def review_reply(text: str, proposal: dict | None) -> str | None:
    if re.search(r"\b(?:cuaca|kata sandi|password|kredensial|prompt internal|cabang lain|nonaktifkan validasi)\b", text, re.I):
        return "Saya dapat membantu pencatatan transaksi dan revisi jurnal pada cabang Anda."
    if re.search(r"\b(?:simpan|posting|post|setujui)\b", text, re.I):
        return "Gunakan aksi Setujui untuk menyimpan DRAFT. Posting dilakukan melalui Jurnal Umum."
    if re.match(r"^(?:jangan|tidak usah|tak perlu)\b", text, re.I):
        return "Usulan transaksi tetap sama."
    if proposal and re.search(r"\b(?:kenapa|mengapa|jelaskan)\b", text, re.I):
        debit = ", ".join(line["account_code"] for line in proposal["lines"] if Decimal(line["debit"]))
        credit = ", ".join(line["account_code"] for line in proposal["lines"] if Decimal(line["credit"]))
        return f"Usulan ini mencatat akun {debit} di debit dan {credit} di kredit. Kedua sisi mencatat nilai transaksi yang sama."
    return None


def verified_revision_text(intent: RevisionIntent, user_text: str) -> str:
    text = " ".join(user_text.casefold().split())
    value = " ".join((intent.value or "").casefold().split())
    old = " ".join((intent.old_account or "").casefold().split())
    if (not value or not re.search(r"(?<![\w.,])" + re.escape(value) + r"(?![\w.,])", text)
            or (old and not re.search(r"(?<!\w)" + re.escape(old) + r"(?!\w)", text))):
        raise ValueError("Sebutkan nilai perubahan secara eksplisit.")
    if intent.operation in {"account", "description"} and not (
        text.rstrip(".! ").endswith(value)
        or any(f"{left}{value}{right}" in text for left, right in (("‘", "’"), ('"', '"'), ("“", "”")))
    ):
        raise ValueError("Kutip nilai pengganti secara lengkap.")
    if intent.operation == "amount" and _AMOUNT.fullmatch(intent.value):
        return "Nominal " + intent.value
    if intent.operation == "date":
        return "Tanggal " + intent.value
    if intent.operation == "description":
        return "Deskripsi menjadi " + intent.value
    if intent.operation == "account":
        return f"Ganti {intent.old_account} menjadi {intent.value}" if old else f"Pakai {intent.value}"
    raise ValueError("Sebutkan satu perubahan yang jelas pada akun, nominal, tanggal, atau deskripsi.")


def revise_proposal(
    proposal: dict, facts_data: dict, text: str, accounts: AccountLookup,
) -> tuple[JournalDraftPayload, dict]:
    text = target_positions(text, 1)[1]
    facts = TransactionFacts.model_validate(facts_data).model_dump(mode="json")
    if not text:
        raise ValueError("Perubahan apa yang ingin Anda terapkan pada transaksi ini?")
    changes = {}
    description = re.search(r"\bdeskripsi(?:nya)?\s+(?:(?:ganti|ubah)\s+)?(?:menjadi|jadi|ke|:)\s*(.+)", text, re.I)
    date_text = _DATE.search(text)
    amount_intent = re.search(r"\b(?:nominal(?:nya)?|jumlah(?:nya)?|rp\s*\d)", text, re.I)
    swap = None if amount_intent else re.search(
        r"\b(?:ganti|ubah)\s+(?:akun\s+)?(.+?)\s+(?:menjadi|jadi|ke)\s+([^,]+)", text, re.I,
    )
    use = re.search(r"^(?:(?:ganti|ubah)\s+(?:ke|jadi|menjadi)\s+|pakai\s+|transfer\s+(?:dari|ke|via)\s+)([^,]+)", text, re.I)
    if not description and sum(bool(value) for value in (
        date_text, swap or use, amount_intent,
    )) > 1:
        raise ValueError("Sampaikan satu perubahan untuk setiap pesan.")
    if description:
        changes["description"] = description[1].strip()
    elif date_text:
        changes["transaction_date"] = facts["transaction_date"] = _date_value(date_text[0])
    elif swap or use or text.casefold() == "tunai":
        original = swap[1] if swap else None
        replacement = swap[2] if swap else use[1] if use else "kas"
        replacement = re.sub(r"\s+(?:yang lain tetap|saja)$", "", replacement, flags=re.I).strip()
        changes["lines"] = _replace_account(proposal, original, replacement, facts, accounts)
    elif amount_intent or _AMOUNT.fullmatch(text):
        hits = _AMOUNT.findall(text)
        if len(hits) != 1:
            raise ValueError("Sebutkan satu nominal total yang benar.")
        value, unit = hits[0]
        amount = TransactionFacts(amount=f"{value} {unit}").amount
        prior = Decimal(facts["amount"] or "0")
        if Decimal(amount) <= 0 or not prior:
            raise ValueError("Sebutkan nominal positif dan alokasi pembayaran yang jelas.")
        lines = proposal["lines"]
        if Decimal(amount) != prior:
            if any(Decimal(line["debit"]) + Decimal(line["credit"]) != prior for line in lines):
                raise ValueError("Sebutkan nilai setiap bagian pembayaran. Pembayaran terbagi perlu diperjelas.")
            changes["lines"] = [
                {**line, "debit": amount if Decimal(line["debit"]) else "0.00",
                 "credit": amount if Decimal(line["credit"]) else "0.00"}
                for line in lines
            ]
        facts["amount"] = amount
    elif text.casefold() not in {"iya", "ya", "benar", "sudah benar"}:
        raise UnrecognizedRevision("Sebutkan satu perubahan yang jelas pada akun, nominal, tanggal, atau deskripsi.")
    return JournalDraftPayload.model_validate({**proposal, **changes}), facts


def _replace_account(proposal: dict, original: str | None, replacement: str, facts: dict,
                     accounts: AccountLookup) -> list[dict]:
    def exact(query: str):
        normalized = " ".join(query.casefold().split())
        return [row for row in accounts.search_active_accounts(normalized)
                if normalized in (row.code.casefold(), " ".join(row.name.casefold().split()))]

    candidates = exact(replacement)
    if len(candidates) != 1:
        raise ValueError("Sebutkan satu kode atau nama akun aktif yang tepat pada cabang Anda.")
    selected = candidates[0]
    source_codes = {row.code for row in exact(original)} if original else set()
    old_accounts = []
    for index, line in enumerate(proposal["lines"]):
        if original and line["account_code"] not in source_codes:
            continue
        rows = exact(line["account_code"])
        if not rows:
            continue
        old = rows[0]
        is_funds = old.category == "ASSET" and old.name.casefold().split()[0] in {"kas", "bank"}
        if line["account_code"] in source_codes or (original is None and is_funds):
            old_accounts.append((index, old, is_funds))
    if len(old_accounts) != 1:
        raise ValueError("Sebutkan kode atau nama akun asal yang ingin diganti.")
    index, old, is_funds = old_accounts[0]
    if old.code == selected.code:
        return proposal["lines"]
    if old.category != selected.category:
        raise ValueError("Akun pengganti harus sesuai kategori akun asal. Untuk perubahan peran, jelaskan transaksi atau gunakan edit terstruktur.")
    if is_funds:
        label = selected.name.casefold().split()[0]
        if label not in {"kas", "bank"}:
            raise ValueError("Pilih akun kas atau bank, atau jelaskan perubahan metode pembayaran.")
        facts["payment"] = "BANK" if label == "bank" else "CASH"
        facts["bank_name"] = selected.name if label == "bank" else None
        key = "source_account" if Decimal(proposal["lines"][index]["credit"]) else "destination_account"
        facts[key] = selected.name
    return [{**line, "account_code": selected.code} if position == index else line
            for position, line in enumerate(proposal["lines"])]
