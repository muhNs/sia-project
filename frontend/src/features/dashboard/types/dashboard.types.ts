import type { BranchSummary } from '@/features/branches/types/branch.types'

export type DashboardStatus = 'AVAILABLE' | 'NO_DATA' | 'PARTIAL_DATA' | 'MISSING_MAPPING' | 'NOT_SUPPORTED' | 'UNDEFINED'

export type DashboardReason =
  | 'CASH_MAPPING_REQUIRED'
  | 'HISTORY_BEFORE_CUTOVER'
  | 'HISTORY_BEFORE_FIRST_POSTED'
  | 'NO_POSTED_HISTORY'
  | 'COVERAGE_STARTS_MID_PERIOD'
  | 'COMPARISON_COVERAGE_UNVERIFIED'
  | 'COMPARISON_LENGTH_MISMATCH'
  | 'NON_POSITIVE_BASE'
  | 'NO_MATCHING_TRANSACTIONS'
  | 'NO_AI_ACTIVITY'
  | 'AI_ACTIVITY_FEED_UNAVAILABLE'

export interface WidgetStatus {
  status: DashboardStatus
  reasonCode: DashboardReason | null
}

interface FilterOption {
  id: string
  label: string
}

export type CategoryScope = 'expenseComposition' | 'revenueBreakdown' | 'recentTransactions'

export interface CategoryOption extends FilterOption {
  appliesTo: CategoryScope[]
}

export interface DashboardFiltersResponse {
  defaultPeriod: string
  timezone: string
  branchFilterEnabled: boolean
  branches: FilterOption[]
  categories: CategoryOption[]
}

export interface DashboardQuery {
  period: string
  branchId?: number
  categoryId: string
  transactionLimit?: number
}

interface EffectiveDates {
  dateFrom: string
  dateTo: string
  asOf: string
}

interface DashboardPeriod extends EffectiveDates {
  key: string
  isPartialMonth: boolean
  comparison: EffectiveDates
}

interface KpiComparison extends WidgetStatus {
  previousValue: string | null
  delta: string | null
  changePct: string | null
  direction: 'UP' | 'DOWN' | 'FLAT' | null
}

interface SparklinePoint extends WidgetStatus {
  period: string
  value: string | null
}

export interface Kpi extends WidgetStatus {
  value: string | null
  comparison: KpiComparison
  sparkline: SparklinePoint[]
}

export interface CashFlowPoint extends WidgetStatus {
  period: string
  dateFrom: string
  dateTo: string
  openingBalance: string | null
  openingImpact: string | null
  cashIn: string | null
  cashOut: string | null
  closingBalance: string | null
}

export interface CashFlow extends WidgetStatus {
  basis: 'NET_PER_JOURNAL'
  points: CashFlowPoint[]
}

interface GroupAmount extends FilterOption {
  amount: string
  sharePct: string | null
}

export interface Breakdown extends WidgetStatus {
  totalAmount: string | null
  renderMode: 'DONUT' | 'BAR' | 'SIGNED_BAR' | 'LIST'
  selectedGroupId: string | null
  items: GroupAmount[]
}

export interface TopAccounts extends WidgetStatus {
  asOf: string
  shareBasis: 'TOP_ASSET_ACCOUNTS'
  totalAmount: string | null
  items: Array<{
    rank: number
    accountCode: string
    accountName: string
    amount: string
    sharePct: string
  }>
}

export interface RecentTransaction {
  journalId: number
  reference: string
  transactionDate: string
  description: string
  categories: string[]
  amount: string
  amountBasis: 'NET_CASH_MOVEMENT' | 'JOURNAL_DEBIT_TOTAL'
  journalTotalDebit: string
  netCashMovement: string | null
  cashDirection: 'IN' | 'OUT' | 'NONE' | 'UNKNOWN' | 'TRANSFER'
  status: 'POSTED'
}

export interface RecentTransactions extends WidgetStatus {
  items: RecentTransaction[]
}

export interface RecentAiActivity extends WidgetStatus {
  actionCode: 'OPEN_AI_AGENT'
  items: Array<{
    eventId: string
    eventType: 'THREAD_UPDATED'
    title: string
    occurredAt: string
    threadId: string
  }>
}

interface DashboardMetadata {
  formulaVersion: '1'
  coverageStart: string | null
  coverageSource: 'CONFIGURED' | 'FIRST_POSTED_JOURNAL' | 'UNKNOWN'
  firstPostedDate: string | null
  profitLossJournalCount: number
  balanceSheetJournalCount: number
  transactionMatchCount: number
  mappingIncomplete: boolean
  unmappedAccountCounts: { revenue: number; expenses: number }
}

export interface BranchDashboardSummary {
  period: DashboardPeriod
  items: Array<{
    branch: BranchSummary
    active: boolean
    coverage: WidgetStatus
    journalCount: number
    revenue: string | null
    expenses: string | null
    netProfit: string | null
  }>
}

export interface DashboardResponse {
  entity: string
  branch: BranchSummary
  currency: 'IDR'
  timezone: string
  period: DashboardPeriod
  filters: { branchId: number; categoryId: string; transactionLimit: number }
  kpis: { totalRevenue: Kpi; totalExpenses: Kpi; netProfit: Kpi; cashBalance: Kpi }
  cashFlow: CashFlow
  expenseComposition: Breakdown
  revenueBreakdown: Breakdown
  topAccounts: TopAccounts
  recentTransactions: RecentTransactions
  recentAiActivity: RecentAiActivity
  metadata: DashboardMetadata
}
