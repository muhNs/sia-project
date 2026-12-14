export type ReportCategory = 'ASSET' | 'LIABILITY' | 'EQUITY' | 'REVENUE' | 'EXPENSE'

export interface ReportRow {
  accountId?: number
  code: string
  name: string
  amountMinor: number
  reportGroup?: string
}

export interface ReportSubtotal {
  category: ReportCategory
  reportGroup: string
  amountMinor: number
}

interface ReportMetadata {
  entity: string
  currency?: 'IDR'
  journalCount: number
  subtotals?: ReportSubtotal[]
}

export interface ProfitLossReport extends ReportMetadata {
  dateFrom: string
  dateTo: string
  revenue: ReportRow[]
  expenses: ReportRow[]
  totalRevenueMinor: number
  totalExpensesMinor: number
  grossProfitMinor?: number | null
  operatingProfitMinor?: number | null
  profitMinor: number
}

export interface BalanceSheetReport extends ReportMetadata {
  asOf: string
  assets: ReportRow[]
  liabilities: ReportRow[]
  equity: ReportRow[]
  totalAssetsMinor: number
  totalLiabilitiesMinor: number
  recordedEquityMinor: number
  unclosedEarningsMinor: number
  totalEquityMinor: number
  liabilitiesAndEquityMinor: number
  differenceMinor: number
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
