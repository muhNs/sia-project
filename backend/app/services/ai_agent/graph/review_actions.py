"""Resolve explicit transaction actions without invoking the journal model."""

from dataclasses import dataclass
import re

from app.services.ai_agent.graph.revision import target_only, target_positions
from app.services.ai_agent.schemas import ResumeAction, TRANSACTION_ACTIONS


_CANCEL = r"(?:batalkan|batal(?:kan)?\s+usulan|abaikan|hapus|tidak\s+jadi|jangan\s+masukkan)"
_RESTORE = r"(?:kembalikan|pulihkan|aktifkan\s+kembali|masukkan\s+kembali)"
_START = r"^(?:(?:tolong|mohon|saya\s+ingin|bisa)\s+)*"
_OPERATION = re.compile(_START + r"(" + _CANCEL + "|" + _RESTORE + r")\b\s*", re.I)
_RESTORE_PRONOUN = re.compile(r"^(?:(?:transaksi|jurnal)\s+)?yang\s+(?:tadi\s+)?(?:dibatalkan|dihapus|diabaikan)$", re.I)
_SPLIT = re.compile(
    r"\s*(?:[,;]\s*)?\b(?:dan|lalu|kemudian)\s+(?=(?:" + _CANCEL + "|" + _RESTORE
    + r"|lanjutkan|buat|ubah|ganti|revisi|setujui|posting|simpan)\b)|\s*;\s*", re.I,
)
_REVIEW_REVISION = re.compile(r"^(?:(?:tolong|mohon)\s+)?(?:ubah|ganti|revisi)\b", re.I)
_FOLLOW = re.compile(r"^(?:lanjutkan|buat(?:kan)?)\s+", re.I)
_FILLER = re.compile(r"\s*(?:dari\s+(?:usulan|batch|daftar)|saja|ya|dulu|kembali)\s*", re.I)


@dataclass(frozen=True)
class ReviewOperation:
    action: str
    transaction_ids: tuple[str, ...]
    text: str = ""


@dataclass(frozen=True)
class ReviewCommand:
    operations: tuple[ReviewOperation, ...] = ()
    question: str | None = None
    pending: dict | None = None

    @property
    def needs_model(self) -> bool:
        return any(operation.action == "revise" for operation in self.operations)


def pending_instruction(text: str, version: int, action: str, targets: list[str], needed: str) -> dict:
    return {"text": text, "proposal_version": version, "action": action,
            "transaction_ids": targets, "needed": needed}


def _split_commands(text: str) -> list[str]:
    # A quoted replacement description belongs to one operation.
    pieces = re.split(r'("[^"]*"|“[^”]*”|‘[^’]*’)', text)
    clauses = [""]
    for index, piece in enumerate(pieces):
        tokens = [piece] if index % 2 else _SPLIT.split(piece)
        clauses[-1] += tokens[0]
        clauses.extend(tokens[1:])
    return [clause.strip(" .,!?") for clause in clauses if clause.strip(" .,!?")]


def resolve_review_command(items: list[dict], action: ResumeAction, pending: dict | None) -> ReviewCommand | None:
    if action.action in TRANSACTION_ACTIONS:
        return ReviewCommand((ReviewOperation(action.action, tuple(action.transaction_ids or ())),))
    if action.action != "clarify":
        return None
    answer = action.answer or ""
    clarifying = bool(
        pending and pending.get("action") == "transaction_review"
        and pending.get("proposal_version") == action.proposal_version and target_only(answer)
    )
    text = pending["text"] if clarifying else answer
    clauses = _split_commands(text)
    if not any(_OPERATION.match(clause) for clause in clauses):
        if re.fullmatch(r"tidak\s+perlu(?:\s+saja)?[ .!?]*", answer, re.I):
            return ReviewCommand(question="Sebutkan tindakan dan transaksi yang dimaksud, misalnya ‘batalkan transaksi pertama’.",
                                 pending=pending)
        return None
    if not items:
        return ReviewCommand(question="Sesi belum memiliki transaksi yang dapat dibatalkan atau dipulihkan.")
    selected = action.transaction_id
    if clarifying:
        positions, _ = target_positions(answer, len(items), bare=True)
        if any(not 1 <= position <= len(items) for position in positions):
            return ReviewCommand(question="Pilih nomor transaksi yang ada dalam usulan.", pending=pending)
        chosen = tuple(items[position - 1]["transaction_id"] for position in positions)
        if selected and chosen != (selected,):
            return ReviewCommand(question="Pilihan pada daftar berbeda dengan pesan. Tentukan target yang sama.", pending=pending)
    else:
        chosen = ()
    operations: list[ReviewOperation] = []
    missing = []
    unresolved = pending.get("unresolved_clauses", []) if clarifying else []
    if clarifying and len(unresolved) != 1:
        return ReviewCommand(question="Ulangi permintaan dengan target untuk setiap aksi.", pending=pending)
    for index, clause in enumerate(clauses):
        match = _OPERATION.match(clause)
        if match:
            name = "restore_transaction" if re.fullmatch(_RESTORE, match[1], re.I) else "cancel_transaction"
            argument = clause[match.end():]
            positions, rest = target_positions(argument, len(items), bare=True)
            eligible = [item["transaction_id"] for item in items
                        if (item["status"] == "CANCELLED") == (name == "restore_transaction")]
            implicit = not argument or name == "restore_transaction" and _RESTORE_PRONOUN.fullmatch(argument)
            if not implicit and re.sub(_FILLER, "", rest).strip():
                return ReviewCommand(question="Sebutkan hanya transaksi yang akan dibatalkan atau dipulihkan, lalu nyatakan aksi lain secara terpisah.")
        elif follow := _FOLLOW.match(clause):
            name = "continue"
            positions, rest = target_positions(clause[follow.end():], len(items), bare=True)
            eligible = []
            if not positions or re.sub(_FILLER, "", rest).strip():
                return ReviewCommand(question="Sebutkan nomor transaksi yang ingin dilanjutkan.")
        elif _REVIEW_REVISION.match(clause):
            name = "revise"
            positions, _ = target_positions(clause, len(items))
            eligible = [item["transaction_id"] for item in items if item["status"] != "CANCELLED"]
        else:
            return ReviewCommand(question="Perjelas tindakan untuk setiap transaksi. Persetujuan dilakukan melalui aksi Setujui.")

        if any(not 1 <= position <= len(items) for position in positions):
            return ReviewCommand(question="Nomor transaksi tidak ditemukan. Periksa nomor pada daftar usulan.")
        ids = tuple(items[position - 1]["transaction_id"] for position in positions)
        if clarifying and index in unresolved:
            ids = chosen
        elif ids and selected and not clarifying and ids != (selected,):
            missing.append(index)
        elif not ids and not selected and len(eligible) != 1:
            missing.append(index)
        elif not ids:
            ids = (selected,) if selected else tuple(eligible)
        if name == "revise" and len(ids) > 1:
            return ReviewCommand(question="Sebutkan satu transaksi untuk setiap revisi.")
        operations.append(ReviewOperation(name, ids, clause))

    if missing:
        targets = list(dict.fromkeys(target for operation in operations for target in operation.transaction_ids))
        return ReviewCommand(
            question="Tentukan transaksi yang dimaksud, misalnya ‘transaksi kedua’. Jika ada beberapa aksi, sebutkan target pada setiap aksi.",
            pending={**pending_instruction(text, action.proposal_version, "transaction_review", targets, "target"),
                     "unresolved_clauses": missing},
        )
    assigned: dict[str, str] = {}
    for operation in operations:
        for transaction_id in operation.transaction_ids:
            if transaction_id in assigned:
                return ReviewCommand(question="Ada beberapa aksi untuk transaksi yang sama. Pilih satu aksi per transaksi.")
            assigned[transaction_id] = operation.action
    return ReviewCommand(tuple(operations))
