"""Backend-side validation and assembly of an LLM journal plan."""

from decimal import Decimal

from app.services.ai_agent.schemas import JournalPlan, TransactionFacts
from app.services.journals.schemas import JournalDraftPayload


def make_proposal(item: dict, plan: JournalPlan) -> JournalDraftPayload:
    if plan.clarification:
        raise ValueError(plan.clarification)
    facts = TransactionFacts.model_validate(item["facts"])
    if facts.amount is None or facts.transaction_date is None:
        raise ValueError("Nominal atau tanggal transaksi belum pasti.")
    total = Decimal(facts.amount)
    paid = Decimal(facts.cash_amount) if facts.cash_amount is not None else total
    if total <= 0 or paid < 0 or paid > total:
        raise ValueError("Nominal atau alokasi pembayaran tidak valid.")
    amounts = {"total": total, "paid": paid, "remainder": total - paid}
    roles = {role["role_id"] for role in item["account_roles"]}
    candidates = item["candidates"]
    if len(plan.lines) < 2:
        raise ValueError("Usulan jurnal memerlukan minimal dua baris.")
    lines = []
    for line in plan.lines:
        if line.role_id not in roles:
            raise ValueError("Role usulan tidak terdapat dalam rencana transaksi.")
        if not any(row["code"] == line.account_code for row in candidates.get(line.role_id, [])):
            raise ValueError("Kode akun di luar kandidat role transaksi ini.")
        amount = amounts[line.amount_source]
        if amount <= 0:
            raise ValueError("Setiap baris jurnal harus memiliki satu sisi positif.")
        lines.append({"account_code": line.account_code,
                      "debit": format(amount if line.side == "DEBIT" else Decimal(0), ".2f"),
                      "credit": format(amount if line.side == "CREDIT" else Decimal(0), ".2f")})
    debit = sum((Decimal(line["debit"]) for line in lines), Decimal(0))
    credit = sum((Decimal(line["credit"]) for line in lines), Decimal(0))
    if debit != credit or debit != total:
        raise ValueError("Total debit dan kredit harus seimbang dan sesuai nominal transaksi.")
    return JournalDraftPayload(transaction_date=facts.transaction_date,
                               description=item["description"], lines=lines)
