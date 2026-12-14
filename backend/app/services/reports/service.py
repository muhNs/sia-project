"""Agregasi jurnal terposting dan perhitungan laporan keuangan."""

from datetime import date
from decimal import Decimal

from sqlalchemy import String, cast, distinct, func, literal, or_, select, union_all
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.models.account import Account
from app.database.models.enums import AccountCategory
from app.database.models.journal import POSTED_JOURNAL_FILTER, Journal, JournalDetail
from app.services.reports.schemas import (
    BalanceSheetQuery,
    BalanceSheetResponse,
    ProfitLossQuery,
    ProfitLossResponse,
    ReportAccount,
    ReportGroup,
    ReportSubtotal,
)


_BALANCE_SHEET_CATEGORIES = (AccountCategory.ASSET, AccountCategory.LIABILITY, AccountCategory.EQUITY)
_PROFIT_LOSS_CATEGORIES = (AccountCategory.REVENUE, AccountCategory.EXPENSE)
_DEBIT_CATEGORIES = {AccountCategory.ASSET, AccountCategory.EXPENSE}
_ZERO = Decimal("0.00")

# Account subcategories are stored as free text. Include their canonical group codes
# and explicit aliases by category so account display names never affect classification.
_SUBCATEGORY_ALIASES = {
    AccountCategory.ASSET: {
        ReportGroup.ASET_LANCAR: (),
        ReportGroup.ASET_TIDAK_LANCAR: ("Aset Tetap", "Aset Nonlancar", "Aset Non Lancar"),
    },
    AccountCategory.LIABILITY: {
        ReportGroup.LIABILITAS_JANGKA_PENDEK: ("Utang Jangka Pendek", "Liabilitas Lancar"),
        ReportGroup.LIABILITAS_JANGKA_PANJANG: ("Utang Jangka Panjang", "Liabilitas Tidak Lancar"),
    },
    AccountCategory.EQUITY: {
        ReportGroup.MODAL: ("Modal Pemilik",),
        ReportGroup.SALDO_LABA: ("Laba Ditahan",),
        ReportGroup.EKUITAS_LAIN: ("Ekuitas Lainnya", "Prive"),
    },
    AccountCategory.REVENUE: {
        ReportGroup.PENJUALAN_BERSIH: ("Penjualan", "Retur Penjualan", "Potongan Penjualan"),
        ReportGroup.PENGHASILAN_OPERASIONAL_LAIN: (
            "Penghasilan Operasional Lainnya", "Pendapatan Operasional Lain", "Pendapatan Operasional Lainnya"
        ),
        ReportGroup.PENGHASILAN_LAIN: ("Penghasilan Lainnya", "Pendapatan Lain", "Pendapatan Lainnya"),
    },
    AccountCategory.EXPENSE: {
        ReportGroup.HPP: ("Harga Pokok Penjualan", "Beban Pokok Penjualan"),
        ReportGroup.BEBAN_OPERASIONAL: ("Beban Operasi",),
        ReportGroup.BEBAN_KEUANGAN: (),
        ReportGroup.BEBAN_LAIN: ("Beban Lainnya",),
        ReportGroup.BEBAN_PAJAK_PENGHASILAN: (),
    },
}


def _subcategory_key(value: str) -> str:
    return "_".join(value.replace("_", " ").upper().split())


_GROUP_BY_SUBCATEGORY = {
    category: {
        _subcategory_key(value): group
        for group, aliases in groups.items()
        for value in (group.value, *aliases)
    }
    for category, groups in _SUBCATEGORY_ALIASES.items()
}
_GROUP_ORDER = {group: position for position, group in enumerate(ReportGroup)}
AccountBalances = dict[AccountCategory, list[ReportAccount]]
ReportPeriod = tuple[date, date]


class ReportDataIntegrityError(Exception):
    pass


def resolve_report_group(category: AccountCategory, subcategory: str | None) -> ReportGroup:
    return _GROUP_BY_SUBCATEGORY[category].get(
        _subcategory_key(subcategory or ""), ReportGroup.BELUM_DIPETAKAN
    )


def _report_details(date_to: date, date_from: date | None):
    # Read the raw enum value so an invalid legacy category can produce an API error.
    category = cast(Account.kategori_akun, String)
    account_code = func.coalesce(Account.kode_akun, JournalDetail.kode_akun)
    statement = (
        select(
            Journal.id.label("journal_id"),
            Journal.tanggal.label("transaction_date"),
            account_code.label("account_code"),
            Account.nama_akun.label("account_name"),
            category.label("category"),
            Account.subkategori_akun.label("subcategory"),
            JournalDetail.debit,
            JournalDetail.kredit,
        )
        .select_from(JournalDetail)
        .join(Journal, Journal.id == JournalDetail.journal_id)
        .outerjoin(Account, Account.kode_akun == JournalDetail.kode_akun)
        .where(POSTED_JOURNAL_FILTER, Journal.tanggal <= date_to)
    )
    if date_from is not None:
        # Keep invalid or missing categories in scope so they cannot cause partial totals.
        statement = statement.where(
            Journal.tanggal >= date_from,
            or_(category.is_(None), category.not_in(_BALANCE_SHEET_CATEGORIES)),
        )

    return statement.cte("report_details")


def _report_statement(date_to: date, date_from: date | None):
    details = _report_details(date_to, date_from)
    account_columns = (
        details.c.account_code, details.c.account_name, details.c.category, details.c.subcategory
    )
    # Totals and the distinct header count share the same scope in one SQL statement.
    journal_count = select(func.count(distinct(details.c.journal_id))).scalar_subquery()
    return select(
        *account_columns,
        func.sum(details.c.debit),
        func.sum(details.c.kredit),
        journal_count,
    ).group_by(*account_columns)


def _report_category(code: str, name: str | None, raw_category: str | None) -> AccountCategory:
    if name is None:
        raise ReportDataIntegrityError(f"Akun {code} pada detail jurnal terposting tidak ditemukan.")
    try:
        return AccountCategory(raw_category)
    except ValueError as exc:
        raise ReportDataIntegrityError(f"Kategori utama akun {code} tidak dikenal.") from exc


def _signed_amount(category: AccountCategory, debit: Decimal, credit: Decimal) -> Decimal:
    return debit - credit if category in _DEBIT_CATEGORIES else credit - debit


def _account_balances(
    db: Session, date_to: date, *, date_from: date | None = None
) -> tuple[AccountBalances, int]:
    accounts: AccountBalances = {category: [] for category in AccountCategory}
    journal_count = 0
    rows = db.execute(_report_statement(date_to, date_from))
    for code, name, raw_category, subcategory, debit, credit, journal_count in rows:
        category = _report_category(code, name, raw_category)
        group = resolve_report_group(category, subcategory)
        amount = _signed_amount(category, debit, credit)
        accounts[category].append(
            ReportAccount(account_code=code, account_name=name, report_group=group, amount=amount)
        )

    for rows_by_category in accounts.values():
        rows_by_category.sort(key=lambda row: (_GROUP_ORDER[row.report_group], row.account_code))
    return accounts, journal_count


def get_profit_loss_totals_by_period(
    db: Session, periods: list[ReportPeriod]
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
    details = _report_details(max(end for _, end in periods), min(start for start, _ in periods))
    columns = (windows.c.position, details.c.account_code, details.c.account_name, details.c.category)
    statement = (
        select(*columns, func.sum(details.c.debit), func.sum(details.c.kredit))
        .select_from(windows)
        .join(details, details.c.transaction_date.between(windows.c.start_date, windows.c.end_date))
        .group_by(*columns)
    )
    totals = [{category: _ZERO for category in _PROFIT_LOSS_CATEGORIES} for _ in periods]
    for index, code, name, raw_category, debit, credit in db.execute(statement):
        category = _report_category(code, name, raw_category)
        totals[index][category] += _signed_amount(category, debit, credit)
    return {
        period: (values[AccountCategory.REVENUE], values[AccountCategory.EXPENSE])
        for period, values in zip(periods, totals, strict=True)
    }


def _total(accounts: list[ReportAccount]) -> Decimal:
    return sum((row.amount for row in accounts), _ZERO)


def _subtotals(accounts: AccountBalances, categories: tuple[AccountCategory, ...]) -> list[ReportSubtotal]:
    totals: dict[tuple[AccountCategory, ReportGroup], Decimal] = {}
    for category in categories:
        for row in accounts[category]:
            key = (category, row.report_group)
            totals[key] = totals.get(key, _ZERO) + row.amount
    return [
        ReportSubtotal(category=category, report_group=group, amount=amount)
        for (category, group), amount in totals.items()
    ]


def get_profit_loss(db: Session, query: ProfitLossQuery) -> ProfitLossResponse:
    accounts, journal_count = _account_balances(db, query.date_to, date_from=query.date_from)
    revenue, expenses = (accounts[category] for category in _PROFIT_LOSS_CATEGORIES)
    total_revenue, total_expenses = _total(revenue), _total(expenses)
    subtotals = _subtotals(accounts, _PROFIT_LOSS_CATEGORIES)
    group_totals = {subtotal.report_group: subtotal.amount for subtotal in subtotals}

    gross_profit = operating_profit = None
    has_unmapped_balance = any(
        row.report_group == ReportGroup.BELUM_DIPETAKAN and row.amount != _ZERO
        for row in [*revenue, *expenses]
    )
    has_sales_or_hpp_activity = ReportGroup.PENJUALAN_BERSIH in group_totals or ReportGroup.HPP in group_totals
    if has_sales_or_hpp_activity and not has_unmapped_balance:
        net_sales = group_totals.get(ReportGroup.PENJUALAN_BERSIH, _ZERO)
        cost_of_sales = group_totals.get(ReportGroup.HPP, _ZERO)
        gross_profit = net_sales - cost_of_sales
        operating_profit = (
            gross_profit
            + group_totals.get(ReportGroup.PENGHASILAN_OPERASIONAL_LAIN, _ZERO)
            - group_totals.get(ReportGroup.BEBAN_OPERASIONAL, _ZERO)
        )

    settings = get_settings()
    return ProfitLossResponse(
        entity=settings.business_name or settings.app_name,
        date_from=query.date_from,
        date_to=query.date_to,
        journal_count=journal_count,
        revenue=revenue,
        expenses=expenses,
        subtotals=subtotals,
        total_revenue=total_revenue,
        total_expenses=total_expenses,
        gross_profit=gross_profit,
        operating_profit=operating_profit,
        profit=total_revenue - total_expenses,
    )


def get_balance_sheet(db: Session, query: BalanceSheetQuery) -> BalanceSheetResponse:
    accounts, journal_count = _account_balances(db, query.as_of)
    assets, liabilities, equity = (accounts[category] for category in _BALANCE_SHEET_CATEGORIES)
    total_assets, total_liabilities, recorded_equity = _total(assets), _total(liabilities), _total(equity)
    unclosed_earnings = _total(accounts[AccountCategory.REVENUE]) - _total(accounts[AccountCategory.EXPENSE])
    total_equity = recorded_equity + unclosed_earnings
    liabilities_and_equity = total_liabilities + total_equity
    difference = total_assets - liabilities_and_equity

    settings = get_settings()
    return BalanceSheetResponse(
        entity=settings.business_name or settings.app_name,
        as_of=query.as_of,
        journal_count=journal_count,
        assets=assets,
        liabilities=liabilities,
        equity=equity,
        subtotals=_subtotals(accounts, _BALANCE_SHEET_CATEGORIES),
        total_assets=total_assets,
        total_liabilities=total_liabilities,
        recorded_equity=recorded_equity,
        unclosed_earnings=unclosed_earnings,
        total_equity=total_equity,
        liabilities_and_equity=liabilities_and_equity,
        difference=difference,
        is_balanced=difference == _ZERO,
    )
