"""Query and response models for the monthly financial dashboard."""

from datetime import date, datetime
from enum import StrEnum
from typing import Literal

from pydantic import Field

from app.services.branches.schemas import BranchSummary
from app.services.reports.schemas import ReportAmount, ReportModel


class DashboardQuery(ReportModel):
    period: str | None = Field(default=None, pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$")
    branch_id: str | None = Field(default=None, min_length=1, max_length=20)
    category_id: str = Field(default="all", min_length=1, max_length=80)
    transaction_limit: int = Field(default=5, ge=1, le=20)


class WidgetStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    NO_DATA = "NO_DATA"
    PARTIAL_DATA = "PARTIAL_DATA"
    MISSING_MAPPING = "MISSING_MAPPING"
    NOT_SUPPORTED = "NOT_SUPPORTED"
    UNDEFINED = "UNDEFINED"


class ReasonCode(StrEnum):
    CASH_MAPPING_REQUIRED = "CASH_MAPPING_REQUIRED"
    HISTORY_BEFORE_CUTOVER = "HISTORY_BEFORE_CUTOVER"
    HISTORY_BEFORE_FIRST_POSTED = "HISTORY_BEFORE_FIRST_POSTED"
    NO_POSTED_HISTORY = "NO_POSTED_HISTORY"
    COVERAGE_STARTS_MID_PERIOD = "COVERAGE_STARTS_MID_PERIOD"
    COMPARISON_COVERAGE_UNVERIFIED = "COMPARISON_COVERAGE_UNVERIFIED"
    COMPARISON_LENGTH_MISMATCH = "COMPARISON_LENGTH_MISMATCH"
    NON_POSITIVE_BASE = "NON_POSITIVE_BASE"
    NO_MATCHING_TRANSACTIONS = "NO_MATCHING_TRANSACTIONS"
    NO_AI_ACTIVITY = "NO_AI_ACTIVITY"
    AI_ACTIVITY_FEED_UNAVAILABLE = "AI_ACTIVITY_FEED_UNAVAILABLE"


class Widget(ReportModel):
    status: WidgetStatus = WidgetStatus.AVAILABLE
    reason_code: ReasonCode | None = None


class EffectiveDates(ReportModel):
    date_from: date
    date_to: date
    as_of: date


class Period(EffectiveDates):
    key: str
    is_partial_month: bool
    comparison: EffectiveDates


class EffectiveFilters(ReportModel):
    branch_id: str
    category_id: str
    transaction_limit: int


class FilterOption(ReportModel):
    id: str
    label: str


class CategoryOption(FilterOption):
    applies_to: list[Literal["expenseComposition", "revenueBreakdown", "recentTransactions"]]


class DashboardFiltersResponse(ReportModel):
    default_period: str = Field(examples=["2026-12"])
    timezone: str
    branch_id: str
    branch_filter_enabled: bool
    branches: list[FilterOption]
    categories: list[CategoryOption]


class KpiComparison(Widget):
    previous_value: ReportAmount | None = Field(default=None, description="Nominal pembanding dalam IDR.")
    delta: ReportAmount | None = Field(default=None, description="Selisih bertanda dalam IDR.")
    change_pct: ReportAmount | None = Field(default=None, description="Persentase dengan dua desimal.", examples=["170.00"])
    direction: Literal["UP", "DOWN", "FLAT"] | None = None


class SparklinePoint(Widget):
    period: str
    value: ReportAmount | None


class Kpi(Widget):
    value: ReportAmount | None = Field(description="Nominal IDR atau null bila tidak tersedia.", examples=["135000.00"])
    comparison: KpiComparison
    sparkline: list[SparklinePoint] = Field(min_length=6, max_length=6)


class Kpis(ReportModel):
    total_revenue: Kpi
    total_expenses: Kpi
    net_profit: Kpi
    cash_balance: Kpi


class CashFlowPoint(Widget):
    period: str
    date_from: date
    date_to: date
    opening_balance: ReportAmount | None = None
    opening_impact: ReportAmount | None = None
    cash_in: ReportAmount | None = None
    cash_out: ReportAmount | None = None
    closing_balance: ReportAmount | None = None


class CashFlow(Widget):
    basis: Literal["NET_PER_JOURNAL"] = "NET_PER_JOURNAL"
    points: list[CashFlowPoint] = Field(min_length=12, max_length=12)


class GroupAmount(FilterOption):
    amount: ReportAmount
    share_pct: ReportAmount | None


class Breakdown(Widget):
    total_amount: ReportAmount | None
    render_mode: Literal["DONUT", "BAR", "SIGNED_BAR", "LIST"]
    selected_group_id: str | None
    items: list[GroupAmount]


class TopAccount(ReportModel):
    rank: int
    account_code: str
    account_name: str
    amount: ReportAmount
    share_pct: ReportAmount


class TopAccounts(Widget):
    as_of: date
    share_basis: Literal["TOP_ASSET_ACCOUNTS"] = "TOP_ASSET_ACCOUNTS"
    total_amount: ReportAmount | None
    items: list[TopAccount] = Field(max_length=5)


class RecentTransaction(ReportModel):
    journal_id: int
    reference: str
    transaction_date: date
    description: str
    categories: list[str]
    amount: ReportAmount
    amount_basis: Literal["NET_CASH_MOVEMENT", "JOURNAL_DEBIT_TOTAL"]
    journal_total_debit: ReportAmount
    net_cash_movement: ReportAmount | None
    cash_direction: Literal["IN", "OUT", "NONE", "UNKNOWN", "TRANSFER"]
    status: Literal["POSTED"] = "POSTED"


class RecentTransactions(Widget):
    items: list[RecentTransaction] = Field(max_length=20)


class AiActivity(ReportModel):
    event_id: str
    event_type: Literal["THREAD_UPDATED"] = "THREAD_UPDATED"
    title: str
    occurred_at: datetime
    thread_id: str


class RecentAiActivity(Widget):
    items: list[AiActivity] = Field(max_length=5)
    action_code: Literal["OPEN_AI_AGENT"] = "OPEN_AI_AGENT"


class UnmappedAccountCounts(ReportModel):
    revenue: int
    expenses: int


class DashboardMetadata(ReportModel):
    formula_version: Literal["1"] = "1"
    coverage_start: date | None
    coverage_source: Literal["CONFIGURED", "FIRST_POSTED_JOURNAL", "UNKNOWN"]
    first_posted_date: date | None = None
    profit_loss_journal_count: int
    balance_sheet_journal_count: int
    transaction_match_count: int
    mapping_incomplete: bool
    unmapped_account_counts: UnmappedAccountCounts


class DashboardResponse(ReportModel):
    entity: str
    branch: BranchSummary
    currency: Literal["IDR"] = "IDR"
    timezone: str
    period: Period
    filters: EffectiveFilters
    kpis: Kpis
    cash_flow: CashFlow
    expense_composition: Breakdown
    revenue_breakdown: Breakdown
    top_accounts: TopAccounts
    recent_transactions: RecentTransactions
    recent_ai_activity: RecentAiActivity
    metadata: DashboardMetadata


class BranchDashboardSummary(ReportModel):
    branch: BranchSummary
    active: bool
    coverage: Widget
    journal_count: int
    revenue: ReportAmount | None
    expenses: ReportAmount | None
    net_profit: ReportAmount | None


class BranchesDashboardResponse(ReportModel):
    period: Period
    items: list[BranchDashboardSummary]
