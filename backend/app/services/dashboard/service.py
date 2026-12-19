"""Build dashboard widgets from the same posted journals as Reports."""

from calendar import monthrange
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import String, cast, func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.report_groups import REPORT_GROUPS, REPORT_GROUP_ORDER, UNMAPPED, ReportGroupValue
from app.database.models.account import Account
from app.database.models.ai_agent_thread import AIAgentThread
from app.database.models.branch import Branch
from app.database.models.enums import AccountCategory, JournalType, UserRole
from app.database.models.journal import POSTED_JOURNAL_FILTER, Journal, JournalDetail
from app.database.models.user import User
from app.services.ai_agent.service import owned_threads
from app.services.branches.schemas import AccountingConfig, BranchSummary
from app.services.branches.service import accounting_config
from app.services.dashboard.cash import ZERO, get_cash_flow
from app.services.dashboard.schemas import (
    AiActivity, BranchDashboardSummary, BranchesDashboardResponse, Breakdown, CategoryOption, DashboardFiltersResponse, DashboardMetadata,
    DashboardQuery, DashboardResponse, EffectiveDates, EffectiveFilters, FilterOption, GroupAmount,
    Kpi, KpiComparison, Kpis, Period, ReasonCode, RecentAiActivity, RecentTransaction,
    RecentTransactions, SparklinePoint, TopAccount, TopAccounts, UnmappedAccountCounts,
    Widget, WidgetStatus,
)
from app.services.reports import service as reports
from app.services.reports.schemas import BalanceSheetQuery, ProfitLossQuery, ReportAccount


PROFIT_LOSS_CATEGORIES = {AccountCategory.REVENUE, AccountCategory.EXPENSE}


class DashboardFilterError(ValueError):
    pass


def business_date(timezone_name: str) -> date:
    try:
        tz = ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError:
        if timezone_name != "Asia/Jakarta":
            raise
        tz = timezone(timedelta(hours=7), "Asia/Jakarta")
    return datetime.now(tz).date()


def _month(start: date, offset: int, last_day: int | None = None) -> EffectiveDates:
    year, month_index = divmod(start.year * 12 + start.month - 1 + offset, 12)
    month = month_index + 1
    first = date(year, month, 1)
    end = date(year, month, min(last_day or 31, monthrange(year, month)[1]))
    return EffectiveDates(date_from=first, date_to=end, as_of=end)


def _calendar(requested: str | None, today: date) -> tuple[Period, list[EffectiveDates], bool]:
    current = today.replace(day=1)
    try:
        start = date.fromisoformat(f"{requested}-01") if requested else current
    except ValueError as exc:
        raise DashboardFilterError("Periode harus memakai bulan kalender YYYY-MM.") from exc
    if start > current:
        raise DashboardFilterError("Periode tidak boleh setelah bulan bisnis berjalan.")
    cutoff = today.day if start == current else None
    try:
        months = [_month(start, offset) for offset in range(-11, 0)] + [_month(start, 0, cutoff)]
        comparison = _month(start, -1, cutoff)
    except ValueError as exc:
        raise DashboardFilterError("Periode terlalu awal untuk membentuk seri 12 bulan.") from exc
    selected = months[-1]
    period = Period(**selected.model_dump(), key=start.isoformat()[:7],
                    comparison=comparison, is_partial_month=selected.date_to < _month(start, 0).date_to)
    return period, months, cutoff is None or comparison.date_to.day == cutoff


@dataclass(frozen=True)
class Coverage:
    confirmed_start: date | None
    first_posted: date | None

    @property
    def source(self) -> Literal["CONFIGURED", "FIRST_POSTED_JOURNAL", "UNKNOWN"]:
        if self.confirmed_start:
            return "CONFIGURED"
        return "FIRST_POSTED_JOURNAL" if self.first_posted else "UNKNOWN"

    def state(self, dates: EffectiveDates) -> Widget:
        start = self.confirmed_start or self.first_posted
        if start is None:
            return Widget(status=WidgetStatus.NO_DATA, reason_code=ReasonCode.NO_POSTED_HISTORY)
        if dates.date_to < start:
            reason = (ReasonCode.HISTORY_BEFORE_CUTOVER if self.confirmed_start
                      else ReasonCode.HISTORY_BEFORE_FIRST_POSTED)
            return Widget(status=WidgetStatus.NO_DATA, reason_code=reason)
        if dates.date_from < start:
            return Widget(status=WidgetStatus.PARTIAL_DATA, reason_code=ReasonCode.COVERAGE_STARTS_MID_PERIOD)
        return Widget()


@dataclass(frozen=True)
class Group:
    account_id: int
    category: AccountCategory
    code: ReportGroupValue
    label: str

    @property
    def id(self) -> str:
        return f"{self.category.value}.{self.code}"


def _classification(
    db: Session, branch_id: int, config: AccountingConfig,
) -> tuple[dict[str, Group], frozenset[str] | None, dict[str, CategoryOption]]:
    groups: dict[str, Group] = {}
    for account_id, code, raw_category, value in db.execute(
        select(Account.id, Account.kode_akun, cast(Account.kategori_akun, String), Account.report_group)
        .where(Account.branch_id == branch_id)
        .order_by(Account.kode_akun)
    ):
        try:
            category = AccountCategory(raw_category)
        except ValueError:
            continue  # Reports detects invalid categories on posted detail.
        group = reports.report_group_for_account(code, category, value)
        label = "Belum Dipetakan" if group == UNMAPPED else REPORT_GROUPS[category][group]
        groups[code] = Group(account_id, category, group, label)

    configured_cash = config.dashboard_cash_account_codes
    cash_codes: frozenset[str] | None = frozenset(configured_cash)
    if (not cash_codes or len(cash_codes) != len(configured_cash)
            or any(code not in groups or groups[code].category != AccountCategory.ASSET for code in cash_codes)):
        cash_codes = None

    options = {"all": CategoryOption(
        id="all", label="Semua Kategori", applies_to=["expenseComposition", "revenueBreakdown", "recentTransactions"]
    )}
    for code, group in sorted(groups.items(), key=lambda item: REPORT_GROUP_ORDER[item[1].code]):
        if group.category == AccountCategory.EXPENSE:
            scopes = ["expenseComposition", "recentTransactions"]
        elif group.category == AccountCategory.REVENUE:
            scopes = ["revenueBreakdown", "recentTransactions"]
        elif _noncash_group(group, code, cash_codes):
            scopes = ["recentTransactions"]
        else:
            continue
        options.setdefault(group.id, CategoryOption(
            id=group.id, label=group.label, applies_to=scopes,
        ))
    return groups, cash_codes, options


def _noncash_group(group: Group, code: str, cash_codes: frozenset[str] | None) -> bool:
    return group.category != AccountCategory.ASSET or cash_codes is not None and code not in cash_codes


def get_filters(db: Session, branch: Branch, actor: User) -> DashboardFiltersResponse:
    settings = get_settings()
    _, _, options = _classification(db, branch.id, accounting_config(branch))
    branches = db.scalars(select(Branch).order_by(Branch.id)).all() if actor.role == UserRole.ADMIN else [branch]
    return DashboardFiltersResponse(
        default_period=business_date(settings.business_timezone).isoformat()[:7],
        timezone=settings.business_timezone,
        branch_id=str(branch.id),
        branch_filter_enabled=actor.role == UserRole.ADMIN,
        branches=[FilterOption(id=str(item.id), label=item.name) for item in branches],
        categories=list(options.values()),
    )


def _percent(value: Decimal, total: Decimal) -> Decimal:
    return (value * 100 / total).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _comparison(
    value: Decimal | None, previous: Decimal | None, current_state: Widget, previous_state: Widget,
    confirmed: bool, same_length: bool,
) -> KpiComparison:
    if current_state.status == WidgetStatus.MISSING_MAPPING:
        return KpiComparison(status=current_state.status, reason_code=current_state.reason_code)
    if not same_length:
        return KpiComparison(previous_value=previous, status=WidgetStatus.UNDEFINED,
                             reason_code=ReasonCode.COMPARISON_LENGTH_MISMATCH)
    if (value is None or previous is None or not confirmed
            or current_state.status != WidgetStatus.AVAILABLE or previous_state.status != WidgetStatus.AVAILABLE):
        return KpiComparison(previous_value=previous, status=WidgetStatus.UNDEFINED,
                             reason_code=ReasonCode.COMPARISON_COVERAGE_UNVERIFIED)
    delta = value - previous
    direction = "UP" if delta > ZERO else "DOWN" if delta < ZERO else "FLAT"
    if previous <= ZERO:
        return KpiComparison(previous_value=previous, delta=delta, direction=direction,
                             status=WidgetStatus.UNDEFINED, reason_code=ReasonCode.NON_POSITIVE_BASE)
    return KpiComparison(previous_value=previous, delta=delta, direction=direction,
                         change_pct=_percent(delta, previous))


def _breakdown(
    rows: list[ReportAccount], total: Decimal, groups: dict[str, Group], options: dict[str, CategoryOption],
    selected_id: str, chart: Literal["DONUT", "BAR"], state: Widget,
) -> tuple[Breakdown, int]:
    scope = "expenseComposition" if chart == "DONUT" else "revenueBreakdown"
    selected_group_id = selected_id if selected_id != "all" and scope in options[selected_id].applies_to else None
    if state.status == WidgetStatus.NO_DATA:
        return Breakdown(**state.model_dump(), total_amount=None, render_mode="LIST",
                         selected_group_id=selected_group_id, items=[]), 0
    amounts: dict[str, Decimal] = {}
    unmapped = 0
    for row in rows:
        group = groups[row.account_code]
        amounts[group.id] = amounts.get(group.id, ZERO) + row.amount
        unmapped += int(row.report_group == UNMAPPED and row.amount != ZERO)
    has_negative = any(amount < ZERO for amount in amounts.values())
    render_mode = "SIGNED_BAR" if has_negative else chart if total > ZERO else "LIST"
    items = [
        GroupAmount(id=key, label=options[key].label, amount=amounts[key],
                    share_pct=_percent(amounts[key], total) if render_mode == chart else None)
        for key in options if key in amounts
    ]
    return Breakdown(**state.model_dump(), total_amount=total, render_mode=render_mode,
                     selected_group_id=selected_group_id, items=items), unmapped


def _top_accounts(assets: list[ReportAccount], as_of: date, state: Widget) -> TopAccounts:
    if state.status == WidgetStatus.NO_DATA:
        return TopAccounts(**state.model_dump(), as_of=as_of, total_amount=None, items=[])
    accounts = sorted((row for row in assets if row.amount > ZERO),
                      key=lambda row: (-row.amount, row.account_code))[:5]
    total = sum((row.amount for row in accounts), ZERO)
    return TopAccounts(
        **state.model_dump(), as_of=as_of, total_amount=total,
        items=[
            TopAccount(rank=rank, account_code=row.account_code, account_name=row.account_name,
                       amount=row.amount, share_pct=_percent(row.amount, total))
            for rank, row in enumerate(accounts, start=1)
        ],
    )


def _recent_transactions(
    db: Session, query: DashboardQuery, period: Period, groups: dict[str, Group],
    cash_codes: frozenset[str] | None, state: Widget, branch_id: int,
) -> tuple[RecentTransactions, int]:
    if state.status == WidgetStatus.NO_DATA:
        return RecentTransactions(**state.model_dump(), items=[]), 0
    conditions = [
        Journal.branch_id == branch_id,
        POSTED_JOURNAL_FILTER, Journal.jenis_jurnal == JournalType.GENERAL,
        Journal.tanggal.between(period.date_from, period.date_to),
    ]
    if query.category_id != "all":
        profit_loss_filter = query.category_id.split(".", 1)[0] in PROFIT_LOSS_CATEGORIES
        matches = [
            group.account_id for code, group in groups.items() if group.id == query.category_id
            and (profit_loss_filter or _noncash_group(group, code, cash_codes))
        ]
        conditions.append(Journal.details.any(JournalDetail.account_id.in_(matches)))
        if not profit_loss_filter:
            nominal_ids = [group.account_id for group in groups.values() if group.category in PROFIT_LOSS_CATEGORIES]
            conditions.append(~Journal.details.any(JournalDetail.account_id.in_(nominal_ids)))
    total = db.scalar(select(func.count(Journal.id)).where(*conditions)) or 0
    if not total:
        return RecentTransactions(status=WidgetStatus.NO_DATA,
                                  reason_code=ReasonCode.NO_MATCHING_TRANSACTIONS, items=[]), 0
    journals = db.scalars(
        select(Journal).where(*conditions)
        .options(selectinload(Journal.details).joinedload(JournalDetail.account))
        .order_by(Journal.tanggal.desc(), Journal.id.desc()).limit(query.transaction_limit)
    )
    items = []
    for journal in journals:
        details = [(row, row.account.kode_akun) for row in journal.details]
        nominal_groups = [groups[code] for _, code in details
                          if groups[code].category in PROFIT_LOSS_CATEGORIES]
        labels = nominal_groups or [
            groups[code] for _, code in details if _noncash_group(groups[code], code, cash_codes)
        ]
        total_debit = sum((row.debit for row, _ in details), ZERO)
        net = None
        direction = "UNKNOWN"
        if cash_codes is not None:
            cash_rows = [row for row, code in details if code in cash_codes]
            net = sum((row.debit - row.kredit for row in cash_rows), ZERO)
            direction = "TRANSFER" if cash_rows and len(cash_rows) == len(details) and not net else "NONE"
            if net:
                direction = "IN" if net > ZERO else "OUT"
        items.append(RecentTransaction(
            journal_id=journal.id, reference=journal.nomor_jurnal, transaction_date=journal.tanggal,
            description=journal.deskripsi, categories=sorted({group.id for group in labels}),
            amount=abs(net) if net else total_debit, amount_basis="NET_CASH_MOVEMENT" if net else "JOURNAL_DEBIT_TOTAL",
            journal_total_debit=total_debit, net_cash_movement=net, cash_direction=direction,
        ))
    return RecentTransactions(**state.model_dump(), items=items), total


def _recent_ai_activity(db: Session, actor: User, branch_id: int) -> RecentAiActivity:
    if actor.role == UserRole.ADMIN:
        return RecentAiActivity(status=WidgetStatus.NOT_SUPPORTED,
                                reason_code=ReasonCode.AI_ACTIVITY_FEED_UNAVAILABLE, items=[])
    threads = db.scalars(owned_threads(actor.id, branch_id).order_by(
        AIAgentThread.updated_at.desc(), AIAgentThread.id.desc()
    ).limit(5)).all()
    if not threads:
        return RecentAiActivity(status=WidgetStatus.NO_DATA, reason_code=ReasonCode.NO_AI_ACTIVITY, items=[])
    titles = {
        "DRAFT_SAVED": "Thread AI diperbarui · Draf tersimpan",
        "READY_FOR_REVIEW": "Thread AI diperbarui · Siap ditinjau",
        "NEEDS_CLARIFICATION": "Thread AI diperbarui · Perlu klarifikasi",
        "NEEDS_CORRECTION": "Thread AI diperbarui · Perlu koreksi",
        "CANCELLED": "Thread AI diperbarui · Dibatalkan",
    }
    items = []
    for thread in threads:
        if thread.updated_at is None:
            continue
        occurred = (thread.updated_at.astimezone(UTC) if thread.updated_at.tzinfo
                    else thread.updated_at.replace(tzinfo=UTC))
        items.append(AiActivity(
            event_id=f"thread:{thread.id}:{occurred.isoformat()}",
            title=titles.get(thread.status, "Thread AI diperbarui"), occurred_at=occurred, thread_id=thread.id,
        ))
    if not items:
        return RecentAiActivity(status=WidgetStatus.NOT_SUPPORTED,
                                reason_code=ReasonCode.AI_ACTIVITY_FEED_UNAVAILABLE, items=[])
    return RecentAiActivity(items=items)


def _coverage(db: Session, branch: Branch, config: AccountingConfig) -> Coverage:
    configured = config.dashboard_coverage_start
    observed = None if configured else db.scalar(
        select(func.min(Journal.tanggal)).where(
            Journal.branch_id == branch.id, POSTED_JOURNAL_FILTER, Journal.details.any(),
        )
    )
    return Coverage(configured, observed)


def get_dashboard(db: Session, query: DashboardQuery, branch: Branch, actor: User) -> DashboardResponse:
    settings = get_settings()
    period, months, same_length = _calendar(query.period, business_date(settings.business_timezone))
    config = accounting_config(branch)
    groups, cash_codes, options = _classification(db, branch.id, config)
    if query.category_id not in options:
        raise DashboardFilterError("categoryId tidak tersedia. Gunakan pilihan dari /dashboard/filters.")

    coverage = _coverage(db, branch, config)
    configured, observed = coverage.confirmed_start, coverage.first_posted
    month_states = [coverage.state(month) for month in months]
    current_state = month_states[-1]
    previous_state = coverage.state(period.comparison)
    profit_loss = reports.get_profit_loss(db, ProfitLossQuery(date_from=period.date_from, date_to=period.date_to), branch)
    balance_sheet = reports.get_balance_sheet(db, BalanceSheetQuery(as_of=period.as_of), branch)
    cash_flow, previous_cash = get_cash_flow(db, branch.id, cash_codes, months, month_states, period.comparison)
    cash_now = cash_flow.points[-1].closing_balance
    if cash_now is not None and cash_codes is not None:
        balance_total = sum((row.amount for row in balance_sheet.assets if row.account_code in cash_codes), ZERO)
        if cash_now != balance_total:
            raise reports.ReportDataIntegrityError("Saldo akun kas dashboard berbeda dari Neraca.")

    spark_months = months[-6:]
    spark_states = month_states[-6:]
    history = [
        (month.date_from, month.date_to) for month, state in zip(spark_months[:-1], spark_states[:-1], strict=True)
        if state.status != WidgetStatus.NO_DATA
    ]
    previous_dates = (period.comparison.date_from, period.comparison.date_to)
    if previous_state.status != WidgetStatus.NO_DATA:
        history.append(previous_dates)
    totals = reports.get_profit_loss_totals_by_period(db, history, branch.id)
    current_amounts = {"revenue": profit_loss.total_revenue, "expenses": profit_loss.total_expenses,
                       "profit": profit_loss.profit}

    def income_point(dates: EffectiveDates, metric: str, state: Widget) -> Decimal | None:
        if state.status == WidgetStatus.NO_DATA:
            return None
        if dates.date_from == period.date_from:
            return current_amounts[metric]
        revenue, expenses = totals[(dates.date_from, dates.date_to)]
        return {"revenue": revenue, "expenses": expenses, "profit": revenue - expenses}[metric]

    def kpi(value: Decimal | None, previous: Decimal | None, state: Widget, points: list[SparklinePoint]) -> Kpi:
        return Kpi(
            status=state.status, reason_code=state.reason_code, value=value, sparkline=points,
            comparison=_comparison(value, previous, state, previous_state, configured is not None, same_length),
        )

    income_cards = {}
    for metric in current_amounts:
        points = [
            SparklinePoint(period=month.date_from.isoformat()[:7], value=income_point(month, metric, state),
                           **state.model_dump())
            for month, state in zip(spark_months, spark_states, strict=True)
        ]
        income_cards[metric] = kpi(points[-1].value, income_point(period.comparison, metric, previous_state),
                                   current_state, points)
    cash_card = kpi(cash_now, previous_cash, cash_flow, [
        SparklinePoint(period=point.period, value=point.closing_balance, status=point.status, reason_code=point.reason_code)
        for point in cash_flow.points[-6:]
    ])
    expense, unmapped_expense = _breakdown(
        profit_loss.expenses, profit_loss.total_expenses, groups, options, query.category_id, "DONUT", current_state
    )
    revenue, unmapped_revenue = _breakdown(
        profit_loss.revenue, profit_loss.total_revenue, groups, options, query.category_id, "BAR", current_state
    )
    transactions, transaction_count = _recent_transactions(db, query, period, groups, cash_codes, current_state, branch.id)

    return DashboardResponse(
        entity=profit_loss.entity, timezone=settings.business_timezone, period=period,
        branch=BranchSummary.model_validate(branch),
        filters=EffectiveFilters(branch_id=str(branch.id), category_id=query.category_id, transaction_limit=query.transaction_limit),
        kpis=Kpis(total_revenue=income_cards["revenue"], total_expenses=income_cards["expenses"],
                  net_profit=income_cards["profit"], cash_balance=cash_card),
        cash_flow=cash_flow, expense_composition=expense, revenue_breakdown=revenue,
        top_accounts=_top_accounts(balance_sheet.assets, period.as_of, current_state),
        recent_transactions=transactions, recent_ai_activity=_recent_ai_activity(db, actor, branch.id),
        metadata=DashboardMetadata(
            coverage_start=configured, coverage_source=coverage.source, first_posted_date=observed,
            profit_loss_journal_count=profit_loss.journal_count, balance_sheet_journal_count=balance_sheet.journal_count,
            transaction_match_count=transaction_count,
            mapping_incomplete=profit_loss.mapping_incomplete or balance_sheet.mapping_incomplete,
            unmapped_account_counts=UnmappedAccountCounts(revenue=unmapped_revenue, expenses=unmapped_expense),
        ),
    )


def get_branches_summary(db: Session, requested_period: str | None) -> BranchesDashboardResponse:
    settings = get_settings()
    period, _, _ = _calendar(requested_period, business_date(settings.business_timezone))
    query = ProfitLossQuery(date_from=period.date_from, date_to=period.date_to)
    items = []
    for branch in db.scalars(select(Branch).order_by(Branch.id)).all():
        coverage = _coverage(db, branch, accounting_config(branch))
        state = coverage.state(period)
        report = reports.get_profit_loss(db, query, branch)
        journals = db.scalar(select(func.count(Journal.id)).where(
            Journal.branch_id == branch.id, POSTED_JOURNAL_FILTER,
            Journal.tanggal.between(period.date_from, period.date_to),
        )) or 0
        show_values = bool(report.journal_count) or (bool(journals) and state.status == WidgetStatus.AVAILABLE)
        items.append(BranchDashboardSummary(
            branch=BranchSummary.model_validate(branch), active=branch.status, coverage=state,
            journal_count=journals, revenue=report.total_revenue if show_values else None,
            expenses=report.total_expenses if show_values else None,
            net_profit=report.profit if show_values else None,
        ))
    return BranchesDashboardResponse(period=period, items=items)
