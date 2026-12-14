import { publicApi } from '@/lib/http'
import { ENTITY_NAME, USE_MOCK_API } from '@/shared/config'
import { readStore } from '@/shared/mock/store'
import { toMinor } from '@/shared/money'
import { calculateBalanceSheet, calculateProfitLoss, validateReportDate } from './reportCalculations'
import type { BalanceSheetReport, ProfitLossReport, ReportRow, ReportSubtotal } from '../types/report.types'

interface AccountDto {
  accountCode: string
  accountName: string
  reportGroup: string
  amount: string
}

type SubtotalDto = Omit<ReportSubtotal, 'amountMinor'> & { amount: string }

interface ReportDto {
  entity: string
  currency: 'IDR'
  journalCount: number
  subtotals: SubtotalDto[]
}

interface ProfitLossDto extends ReportDto {
  dateFrom: string
  dateTo: string
  revenue: AccountDto[]
  expenses: AccountDto[]
  totalRevenue: string
  totalExpenses: string
  grossProfit: string | null
  operatingProfit: string | null
  profit: string
}

interface BalanceSheetDto extends ReportDto {
  asOf: string
  assets: AccountDto[]
  liabilities: AccountDto[]
  equity: AccountDto[]
  totalAssets: string
  totalLiabilities: string
  recordedEquity: string
  unclosedEarnings: string
  totalEquity: string
  liabilitiesAndEquity: string
  difference: string
  isBalanced: boolean
}

function signedMinor(amount: string): number {
  return amount.startsWith('-') ? -toMinor(amount.slice(1)) : toMinor(amount)
}

function mapRow(row: AccountDto): ReportRow {
  return {
    code: row.accountCode,
    name: row.accountName,
    reportGroup: row.reportGroup,
    amountMinor: signedMinor(row.amount),
  }
}

function mapMetadata({ entity, currency, journalCount, subtotals }: ReportDto) {
  return {
    entity,
    currency,
    journalCount,
    subtotals: subtotals.map(({ amount, ...group }) => ({ ...group, amountMinor: signedMinor(amount) })),
  }
}

export async function getProfitLoss(dateFrom: string, dateTo: string, signal?: AbortSignal): Promise<ProfitLossReport> {
  validateReportDate(dateFrom)
  validateReportDate(dateTo)
  if (dateFrom > dateTo) throw new Error('Tanggal mulai tidak boleh melebihi tanggal akhir.')
  if (USE_MOCK_API) return calculateProfitLoss(readStore(), dateFrom, dateTo, ENTITY_NAME)

  const { data } = await publicApi.get<ProfitLossDto>('/reports/profit-loss', {
    params: { dateFrom, dateTo },
    signal,
  })
  return {
    ...mapMetadata(data),
    dateFrom: data.dateFrom,
    dateTo: data.dateTo,
    revenue: data.revenue.map(mapRow),
    expenses: data.expenses.map(mapRow),
    totalRevenueMinor: signedMinor(data.totalRevenue),
    totalExpensesMinor: signedMinor(data.totalExpenses),
    grossProfitMinor: data.grossProfit === null ? null : signedMinor(data.grossProfit),
    operatingProfitMinor: data.operatingProfit === null ? null : signedMinor(data.operatingProfit),
    profitMinor: signedMinor(data.profit),
  }
}

export async function getBalanceSheet(asOf: string, signal?: AbortSignal): Promise<BalanceSheetReport> {
  validateReportDate(asOf)
  if (USE_MOCK_API) return calculateBalanceSheet(readStore(), asOf, ENTITY_NAME)

  const { data } = await publicApi.get<BalanceSheetDto>('/reports/balance-sheet', {
    params: { asOf },
    signal,
  })
  return {
    ...mapMetadata(data),
    asOf: data.asOf,
    assets: data.assets.map(mapRow),
    liabilities: data.liabilities.map(mapRow),
    equity: data.equity.map(mapRow),
    totalAssetsMinor: signedMinor(data.totalAssets),
    totalLiabilitiesMinor: signedMinor(data.totalLiabilities),
    recordedEquityMinor: signedMinor(data.recordedEquity),
    unclosedEarningsMinor: signedMinor(data.unclosedEarnings),
    totalEquityMinor: signedMinor(data.totalEquity),
    liabilitiesAndEquityMinor: signedMinor(data.liabilitiesAndEquity),
    differenceMinor: signedMinor(data.difference),
    isBalanced: data.isBalanced,
  }
}
