"""Agregasi jurnal terposting dan perhitungan laporan keuangan."""

from datetime import date
from decimal import Decimal

from pydantic import Field
from sqlalchemy import String, and_, case, cast, distinct, func, literal, or_, select, union_all
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.report_groups import (
    REPORT_GROUPS, REPORT_GROUP_ORDER, UNMAPPED, ReportGroupValue, stored_report_group,
)
from app.database.models.account import Account
from app.database.models.branch import Branch
from app.database.models.enums import AccountCategory, AccountStatus, ReportGroup
from app.database.models.journal import POSTED_JOURNAL_FILTER, Journal, JournalDetail
from app.services.branches.schemas import BranchSummary
from app.services.reports.schemas import (
    BalanceSheetQuery,
    BalanceSheetResponse,
    ProfitLossQuery,
    ProfitLossResponse,
    ReportAccount,
    ReportSubtotal,
)


_BALANCE_SHEET_CATEGORIES = (AccountCategory.ASSET, AccountCategory.LIABILITY, AccountCategory.EQUITY)
_PROFIT_LOSS_CATEGORIES = (AccountCategory.REVENUE, AccountCategory.EXPENSE)
_DEBIT_CATEGORIES = {AccountCategory.ASSET, AccountCategory.EXPENSE}
_ZERO = Decimal("0.00")


class _AccountBalance(ReportAccount):
    account_code: str
    status: AccountStatus = Field(exclude=True)


AccountBalances = dict[AccountCategory, list[_AccountBalance]]
ReportPeriod = tuple[date, date]


class ReportDataIntegrityError(Exception):
    pass


def report_group_for_account(
    code: str, category: AccountCategory, value: str | None,
) -> ReportGroupValue:
    try:
        return stored_report_group(category, value)
    except ValueError as exc:
        raise ReportDataIntegrityError(f"Report Group akun {code} tidak sesuai dengan kategori akun.") from exc


def _report_details(date_to: date, date_from: date | None, branch_id: int):
    # Read the raw enum value so an invalid legacy category can produce an API error.
    category = cast(Account.kategori_akun, String)
    account_code = func.coalesce(Account.kode_akun, cast(JournalDetail.account_id, String))
    statement = (
        select(
            Journal.id.label("journal_id"),
            Journal.tanggal.label("transaction_date"),
            account_code.label("account_code"),
            Account.nama_akun.label("account_name"),
            category.label("category"),
            Account.report_group.label("report_group"),
            cast(Account.status, String).label("account_status"),
            JournalDetail.debit,
            JournalDetail.kredit,
        )
        .select_from(JournalDetail)
        .join(Journal, and_(Journal.id == JournalDetail.journal_id, Journal.branch_id == JournalDetail.branch_id))
        .outerjoin(Account, and_(Account.id == JournalDetail.account_id, Account.branch_id == JournalDetail.branch_id))
        .where(Journal.branch_id == branch_id, POSTED_JOURNAL_FILTER, Journal.tanggal <= date_to)
    )
    if date_from is not None:
        # Keep invalid or missing categories in scope so they cannot cause partial totals.
        statement = statement.where(
            Journal.tanggal >= date_from,
            or_(category.is_(None), category.not_in(_BALANCE_SHEET_CATEGORIES)),
        )

    return statement.cte("report_details")


def _sum_posted_amount(column):
    # SQL SUM ignores individual NULLs. Keep an incomplete balance invalid.
    return case((func.count(column) == func.count(), func.sum(column)))


def _report_statement(date_to: date, date_from: date | None, branch_id: int):
    details = _report_details(date_to, date_from, branch_id)
    account_columns = (
        details.c.account_code, details.c.account_name, details.c.category, details.c.report_group,
        details.c.account_status,
    )
    # Totals and the distinct header count share the same scope in one SQL statement.
    journal_count = select(func.count(distinct(details.c.journal_id))).scalar_subquery()
    return select(
        *account_columns,
        _sum_posted_amount(details.c.debit),
        _sum_posted_amount(details.c.kredit),
        journal_count,
    ).group_by(*account_columns)


def _report_category(code: str, name: str | None, raw_category: str | None) -> AccountCategory:
    if name is None:
        raise ReportDataIntegrityError(f"Akun {code} pada detail jurnal terposting tidak ditemukan.")
    try:
        return AccountCategory(raw_category)
    except ValueError as exc:
        raise ReportDataIntegrityError(f"Kategori utama akun {code} tidak dikenal.") from exc


def _signed_amount(
    code: str, category: AccountCategory, debit: Decimal | None, credit: Decimal | None,
) -> Decimal:
    if debit is None or credit is None:
        raise ReportDataIntegrityError(f"Nominal jurnal terposting untuk akun {code} tidak lengkap.")
    return debit - credit if category in _DEBIT_CATEGORIES else credit - debit


def _account_balances(
    db: Session, date_to: date, branch_id: int, *, date_from: date | None = None
) -> tuple[AccountBalances, int]:
    accounts: AccountBalances = {category: [] for category in AccountCategory}
    journal_count = 0
    rows = db.execute(_report_statement(date_to, date_from, branch_id))
    for code, name, raw_category, raw_group, raw_status, debit, credit, journal_count in rows:
        category = _report_category(code, name, raw_category)
        group = report_group_for_account(code, category, raw_group)
        try:
            status = AccountStatus(raw_status)
        except ValueError as exc:
            raise ReportDataIntegrityError(f"Status akun {code} tidak dikenal.") from exc
        amount = _signed_amount(code, category, debit, credit)
        accounts[category].append(
            _AccountBalance(account_code=code, account_name=name, report_group=group, amount=amount, status=status)
        )

    for rows_by_category in accounts.values():
        rows_by_category.sort(key=lambda row: (REPORT_GROUP_ORDER[row.report_group], row.account_code))
    return accounts, journal_count


def get_profit_loss_totals_by_period(
    db: Session, periods: list[ReportPeriod], branch_id: int
) -> dict[ReportPeriod, tuple[Decimal, Decimal]]:
    """Batch revenue and expense totals for inclusive windows, including overlapping windows."""
    periods = list(dict.fromkeys(periods))
    if not periods:
        return {}
    windows = union_all(*(
        select(literal(index).label("position"), literal(start).label("start_date"),
               literal(end).label("end_date"))
        for index, (start, end) in enumerate(periods)
    )).cte("report_windows")
    details = _report_details(max(end for _, end in periods), min(start for start, _ in periods), branch_id)
    columns = (
        windows.c.position, details.c.account_code, details.c.account_name, details.c.category, details.c.report_group,
    )
    statement = (
        select(*columns, _sum_posted_amount(details.c.debit), _sum_posted_amount(details.c.kredit))
        .select_from(windows)
        .join(details, details.c.transaction_date.between(windows.c.start_date, windows.c.end_date))
        .group_by(*columns)
    )
    totals = [{category: _ZERO for category in _PROFIT_LOSS_CATEGORIES} for _ in periods]
    for index, code, name, raw_category, raw_group, debit, credit in db.execute(statement):
        category = _report_category(code, name, raw_category)
        report_group_for_account(code, category, raw_group)
        totals[index][category] += _signed_amount(code, category, debit, credit)
    return {
        period: (values[AccountCategory.REVENUE], values[AccountCategory.EXPENSE])
        for period, values in zip(periods, totals, strict=True)
    }


def _total(accounts: list[_AccountBalance]) -> Decimal:
    return sum((row.amount for row in accounts), _ZERO)


def _unmapped_count(rows: list[_AccountBalance]) -> int:
    return sum(row.report_group == UNMAPPED and row.amount != _ZERO for row in rows)


def _subtotals(
    accounts: AccountBalances, categories: tuple[AccountCategory, ...], *, include_empty_groups: bool,
) -> list[ReportSubtotal]:
    totals: dict[tuple[AccountCategory, ReportGroupValue], Decimal] = {}
    for category in categories:
        if include_empty_groups:
            totals.update({(category, group): _ZERO for group in REPORT_GROUPS[category]})
        for row in accounts[category]:
            key = (category, row.report_group)
            totals[key] = totals.get(key, _ZERO) + row.amount
    return [
        ReportSubtotal(category=category, report_group=group, amount=amount)
        for (category, group), amount in sorted(
            totals.items(), key=lambda item: (REPORT_GROUP_ORDER[item[0][1]], categories.index(item[0][0])),
        )
    ]


def _visible_report_rows(
    accounts: AccountBalances, categories: tuple[AccountCategory, ...], subtotals: list[ReportSubtotal],
) -> tuple[dict[AccountCategory, list[ReportAccount]], list[ReportSubtotal]]:
    """Project calculated balances into display rows without changing totals."""
    visible: dict[AccountCategory, list[ReportAccount]] = {category: [] for category in categories}
    visible_groups: set[tuple[AccountCategory, ReportGroupValue]] = set()
    for category, rows in visible.items():
        inactive_amounts: dict[ReportGroupValue, Decimal] = {}
        for account in accounts[category]:
            if account.amount == _ZERO:
                continue
            group = account.report_group
            visible_groups.add((category, group))
            if account.status == AccountStatus.INACTIVE:
                inactive_amounts[group] = inactive_amounts.get(group, _ZERO) + account.amount
            else:
                rows.append(account)
        rows.extend(
            ReportAccount(account_code=None, account_name="Saldo Akun Nonaktif", report_group=group, amount=amount)
            for group, amount in inactive_amounts.items() if amount != _ZERO
        )
        rows.sort(key=lambda row: REPORT_GROUP_ORDER[row.report_group])

    return visible, [row for row in subtotals if (row.category, row.report_group) in visible_groups]


def get_profit_loss(
    db: Session, query: ProfitLossQuery, branch: Branch, *, visible_only: bool = False,
) -> ProfitLossResponse:
    accounts, journal_count = _account_balances(db, query.date_to, branch.id, date_from=query.date_from)
    revenue, expenses = (accounts[category] for category in _PROFIT_LOSS_CATEGORIES)
    total_revenue, total_expenses = _total(revenue), _total(expenses)
    unmapped_count = _unmapped_count(revenue) + _unmapped_count(expenses)
    subtotals = _subtotals(
        accounts, _PROFIT_LOSS_CATEGORIES, include_empty_groups=bool(journal_count and not unmapped_count),
    )
    group_totals = {subtotal.report_group: subtotal.amount for subtotal in subtotals}
    gross_profit = operating_profit = profit_before_tax = None
    if journal_count and not unmapped_count:
        sales_less_hpp = group_totals[ReportGroup.PENJUALAN] - group_totals[ReportGroup.HPP]
        if any(row.report_group in (ReportGroup.PENJUALAN, ReportGroup.HPP) for row in [*revenue, *expenses]):
            gross_profit = sales_less_hpp
        operating_profit = (
            sales_less_hpp
            + group_totals[ReportGroup.PENGHASILAN_OPERASIONAL_LAIN]
            - group_totals[ReportGroup.BEBAN_OPERASIONAL]
        )
        profit_before_tax = (
            operating_profit
            + group_totals[ReportGroup.PENGHASILAN_LAIN]
            - group_totals[ReportGroup.BEBAN_KEUANGAN]
            - group_totals[ReportGroup.BEBAN_LAIN]
        )

    display_revenue: list[ReportAccount] = list(revenue)
    display_expenses: list[ReportAccount] = list(expenses)
    if visible_only:
        visible, subtotals = _visible_report_rows(accounts, _PROFIT_LOSS_CATEGORIES, subtotals)
        display_revenue, display_expenses = (visible[category] for category in _PROFIT_LOSS_CATEGORIES)

    settings = get_settings()
    return ProfitLossResponse(
        entity=settings.business_name or settings.app_name,
        branch=BranchSummary.model_validate(branch),
        date_from=query.date_from,
        date_to=query.date_to,
        journal_count=journal_count,
        revenue=display_revenue,
        expenses=display_expenses,
        subtotals=subtotals,
        total_revenue=total_revenue,
        total_expenses=total_expenses,
        gross_profit=gross_profit,
        operating_profit=operating_profit,
        profit_before_tax=profit_before_tax,
        mapping_incomplete=bool(unmapped_count),
        unmapped_account_count=unmapped_count,
        profit=total_revenue - total_expenses,
    )


def get_balance_sheet(
    db: Session, query: BalanceSheetQuery, branch: Branch, *, visible_only: bool = False,
) -> BalanceSheetResponse:
    accounts, journal_count = _account_balances(db, query.as_of, branch.id)
    assets, liabilities, equity = (accounts[category] for category in _BALANCE_SHEET_CATEGORIES)
    total_assets, total_liabilities, recorded_equity = _total(assets), _total(liabilities), _total(equity)
    unclosed_earnings = _total(accounts[AccountCategory.REVENUE]) - _total(accounts[AccountCategory.EXPENSE])
    total_equity = recorded_equity + unclosed_earnings
    liabilities_and_equity = total_liabilities + total_equity
    difference = total_assets - liabilities_and_equity
    unmapped_count = sum(_unmapped_count(accounts[category]) for category in _BALANCE_SHEET_CATEGORIES)

    subtotals = _subtotals(accounts, _BALANCE_SHEET_CATEGORIES, include_empty_groups=bool(journal_count))
    display_assets: list[ReportAccount] = list(assets)
    display_liabilities: list[ReportAccount] = list(liabilities)
    display_equity: list[ReportAccount] = list(equity)
    if visible_only:
        visible, subtotals = _visible_report_rows(accounts, _BALANCE_SHEET_CATEGORIES, subtotals)
        display_assets, display_liabilities, display_equity = (visible[category] for category in _BALANCE_SHEET_CATEGORIES)

    settings = get_settings()
    return BalanceSheetResponse(
        entity=settings.business_name or settings.app_name,
        branch=BranchSummary.model_validate(branch),
        as_of=query.as_of,
        journal_count=journal_count,
        assets=display_assets,
        liabilities=display_liabilities,
        equity=display_equity,
        subtotals=subtotals,
        mapping_incomplete=bool(unmapped_count),
        unmapped_account_count=unmapped_count,
        total_assets=total_assets,
        total_liabilities=total_liabilities,
        recorded_equity=recorded_equity,
        unclosed_earnings=unclosed_earnings,
        total_equity=total_equity,
        liabilities_and_equity=liabilities_and_equity,
        difference=difference,
        is_balanced=difference == _ZERO,
    )
