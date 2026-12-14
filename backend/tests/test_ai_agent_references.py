from app.services.ai_agent import journal_references
from app.services.ai_agent.journal_references import JournalReferenceLookup


class FakeAccountLookup:
    def __init__(self, active_codes):
        self.active_codes = set(active_codes)

    def search_active_accounts(self, query):
        if query in self.active_codes:
            return [{"code": query, "name": "Akun aktif", "category": "ASSET"}]
        return []


def test_general_references_are_capped_and_require_active_coa(monkeypatch):
    rows = tuple({
        "reference_id": f"REF-{index:04}",
        "description": "gaji desember",
        "date": "2025-01-01",
        "status_referensi": "SIAP_REFERENSI",
        "lines": [{"account_code": "5207", "debit": "1.00", "credit": "0.00"}],
    } for index in range(1, 5))
    monkeypatch.setattr(journal_references, "_load_references", lambda: rows)

    result = JournalReferenceLookup().find(
        "Bayar gaji Desember Eko", FakeAccountLookup({"5207"})
    )

    assert len(result) == 3
    assert all(item["lines"][0]["account_code"] == "5207" for item in result)
