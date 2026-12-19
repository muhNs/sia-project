import type { BranchSummary } from '@/features/branches/types/branch.types'

export type ReportAmountMinor = number | bigint

export type ReportCategory = 'ASSET' | 'LIABILITY' | 'EQUITY' | 'REVENUE' | 'EXPENSE'

export interface ReportRow {
  category?: ReportCategory
  accountId?: number
  code: string
  name: string
  amountMinor: ReportAmountMinor
  reportGroup?: string
}

export interface ReportSubtotal {
  category: ReportCategory
  reportGroup: string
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
  accounts: Array<{ id: number; code: string; name: string; group: ReportCategory }>
  journals: Array<{
    transactionDate: string
    status: 'DRAFT' | 'POSTED'
    lines: Array<{ accountId: number; debitMinor: number; creditMinor: number }>
  }>
}
