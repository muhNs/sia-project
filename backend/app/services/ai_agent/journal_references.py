from functools import lru_cache
import json
from pathlib import Path
import re
from typing import Any, Protocol


class ReferenceAccountLookup(Protocol):
    def search_active_accounts(self, query: str) -> list[Any]: ...


_TOKEN_RE = re.compile(r"[a-z0-9]+", re.IGNORECASE)
_STOP_WORDS = {"dan", "dari", "ke", "di", "yang", "untuk", "pada", "ini", "itu"}


@lru_cache(maxsize=1)
def _load_references() -> tuple[dict, ...]:
    path = Path(__file__).resolve().parent / "references" / "journal_references.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("journal_references.json harus berisi array jurnal.")
    return tuple(row for row in data if isinstance(row, dict) and row.get("status_referensi") == "SIAP_REFERENSI")


def _tokens(value: str) -> set[str]:
    return {token for token in _TOKEN_RE.findall(value.lower()) if token not in _STOP_WORDS}


class JournalReferenceLookup:
    def find(self, description: str, accounts: ReferenceAccountLookup) -> list[dict]:
        query_tokens = _tokens(description)
        ranked: list[tuple[int, str, dict]] = []
        for reference in _load_references():
            reference_tokens = _tokens(str(reference.get("description", "")))
            overlap = query_tokens & reference_tokens
            if not overlap:
                continue
            valid_lines = []
            for line in reference.get("lines", []):
                code = str(line.get("account_code", "")).strip()
                if not code:
                    continue
                matches = accounts.search_active_accounts(code)
                if any(str(getattr(account, "code", account.get("code") if isinstance(account, dict) else "")) == code for account in matches):
                    valid_lines.append({
                        "account_code": code,
                        "account_name": line.get("account_name"),
                        "debit": str(line.get("debit", "0.00")),
                        "credit": str(line.get("credit", "0.00")),
                    })
            if len(valid_lines) != len(reference.get("lines", [])):
                continue
            ranked.append((len(overlap), str(reference.get("reference_id", "")), {
                "reference_id": reference.get("reference_id"),
                "description": reference.get("description"),
                "date": reference.get("date"),
                "lines": valid_lines,
            }))
        ranked.sort(key=lambda item: (-item[0], item[1]))
        return [item[2] for item in ranked[:3]]
