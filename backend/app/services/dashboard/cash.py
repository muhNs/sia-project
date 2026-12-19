"""Cash movement and opening balances under the dashboard cash mapping."""

from datetime import date
from decimal import Decimal

from sqlalchemy import case, extract, func, select
from sqlalchemy.orm import Session

from app.database.models.enums import JournalType
from app.database.models.account import Account
from app.database.models.journal import POSTED_JOURNAL_FILTER, Journal, JournalDetail
from app.services.dashboard.schemas import CashFlow, CashFlowPoint, EffectiveDates, ReasonCode, Widget, WidgetStatus


ZERO = Decimal("0.00")


def get_cash_flow(
    db: Session,
    branch_id: int,
    codes: frozenset[str] | None,
    months: list[EffectiveDates],
    coverage: list[Widget],
    comparison: EffectiveDates,
) -> tuple[CashFlow, Decimal | None]:
    if codes is None:
        missing = Widget(status=WidgetStatus.MISSING_MAPPING, reason_code=ReasonCode.CASH_MAPPING_REQUIRED)
        return CashFlow(
            **missing.model_dump(),
            points=[
                CashFlowPoint(period=month.date_from.isoformat()[:7], date_from=month.date_from,
                              date_to=month.date_to, **missing.model_dump())
                for month in months
            ],
        ), None

    net_cash = JournalDetail.debit - JournalDetail.kredit
    account_ids = select(Account.id).where(Account.branch_id == branch_id, Account.kode_akun.in_(codes))
    cash_conditions = (
        POSTED_JOURNAL_FILTER, Journal.branch_id == branch_id, JournalDetail.account_id.in_(account_ids),
    )
    first_date, last_date = months[0].date_from, months[-1].date_to
    opening = db.scalar(
        select(func.sum(net_cash)).select_from(JournalDetail).join(Journal)
        .where(*cash_conditions, Journal.tanggal < first_date)
    ) or ZERO
    movement = (
        select(Journal.tanggal.label("day"), Journal.jenis_jurnal.label("kind"), func.sum(net_cash).label("net"))
        .select_from(JournalDetail).join(Journal)
        .where(*cash_conditions, Journal.tanggal.between(first_date, last_date))
        .group_by(Journal.id, Journal.tanggal, Journal.jenis_jurnal)
        .cte("cash_by_journal")
    )
    year = extract("year", movement.c.day)
    month_number = extract("month", movement.c.day)
    net = movement.c.net
    opening_entry = movement.c.kind == JournalType.OPENING
    monthly = db.execute(
        select(
            year, month_number,
            func.sum(case((opening_entry, net), else_=ZERO)),
            func.sum(case((~opening_entry & (net > ZERO), net), else_=ZERO)),
            func.sum(case((~opening_entry & (net < ZERO), -net), else_=ZERO)),
            func.sum(case((movement.c.day <= comparison.as_of, net), else_=ZERO)),
        ).group_by(year, month_number)
    )
    activity = {(int(year), int(month)): (impact, cash_in, cash_out, comparable)
                for year, month, impact, cash_in, cash_out, comparable in monthly}
    points = []
    previous_cash = None
    for month, state in zip(months, coverage, strict=True):
        impact, cash_in, cash_out, comparable = activity.get(
            (month.date_from.year, month.date_from.month), (ZERO, ZERO, ZERO, ZERO)
        )
        closing = opening + impact + cash_in - cash_out
        values = {}
        if state.status != WidgetStatus.NO_DATA:
            values = dict(opening_balance=opening, opening_impact=impact, cash_in=cash_in,
                          cash_out=cash_out, closing_balance=closing)
            if month.date_from == comparison.date_from:
                previous_cash = opening + comparable
        points.append(CashFlowPoint(
            period=month.date_from.isoformat()[:7], date_from=month.date_from,
            date_to=month.date_to, **state.model_dump(), **values,
        ))
        opening = closing
    return CashFlow(**coverage[-1].model_dump(), points=points), previous_cash
