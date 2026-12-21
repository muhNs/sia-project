import type { BranchSummary } from '@/features/branches/types/branch.types'
import type { AccountGroup, AccountStatus, ReportGroupValue } from '@/shared/types/account'

export type ReportAmountMinor = number | bigint

export type ReportCategory = AccountGroup

export interface ReportRow {
  code: string | null
  name: string
  amountMinor: ReportAmountMinor
  reportGroup?: ReportGroupValue
}

export interface ReportSubtotal {
  category: ReportCategory
  reportGroup: ReportGroupValue
  amountMinor: ReportAmountMinor
}

interface ReportMetadata {
  entity: string
  branch?: BranchSummary
  mappingIncomplete?: boolean
  unmappedAccountCount?: number
  currency?: 'IDR'
  journalCount: number
  subtotals?: ReportSubtotal[]
}

export interface ProfitLossReport extends ReportMetadata {
  dateFrom: string
  dateTo: string
  revenue: ReportRow[]
  expenses: ReportRow[]
  totalRevenueMinor: ReportAmountMinor
  totalExpensesMinor: ReportAmountMinor
  grossProfitMinor?: ReportAmountMinor | null
  operatingProfitMinor?: ReportAmountMinor | null
  profitBeforeTaxMinor?: ReportAmountMinor | null
  profitMinor: ReportAmountMinor
}

export interface BalanceSheetReport extends ReportMetadata {
  asOf: string
  assets: ReportRow[]
  liabilities: ReportRow[]
  equity: ReportRow[]
  totalAssetsMinor: ReportAmountMinor
  totalLiabilitiesMinor: ReportAmountMinor
  recordedEquityMinor: ReportAmountMinor
  unclosedEarningsMinor: ReportAmountMinor
  totalEquityMinor: ReportAmountMinor
  liabilitiesAndEquityMinor: ReportAmountMinor
  differenceMinor: ReportAmountMinor
  isBalanced: boolean
}

// Structural input keeps calculations independent of persistence and transport.
export interface ReportSource {
  accounts: Array<{ id: number; code: string; name: string; group: ReportCategory; status?: AccountStatus }>
  journals: Array<{
    transactionDate: string
    status: 'DRAFT' | 'POSTED'
    lines: Array<{ accountId: number; debitMinor: number; creditMinor: number }>
  }>
}
