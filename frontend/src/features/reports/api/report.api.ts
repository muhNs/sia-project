import { publicApi } from '@/lib/http'
import { ENTITY_NAME, USE_MOCK_API } from '@/shared/config'
import { readStore } from '@/shared/mock/store'
import { decimalToMinor } from '@/shared/money'
import { calculateBalanceSheet, calculateProfitLoss, validateReportDate } from './reportCalculations'
import type { BalanceSheetReport, ProfitLossReport, ReportRow, ReportSubtotal } from '../types/report.types'

interface AccountDto {
  accountCode: string | null
  accountName: string
  reportGroup: ReportSubtotal['reportGroup']
  amount: string
}

type SubtotalDto = Omit<ReportSubtotal, 'amountMinor'> & { amount: string }

interface ReportDto {
  entity: string
  branch: NonNullable<ProfitLossReport['branch']>
  mappingIncomplete: boolean
  unmappedAccountCount: number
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
  profitBeforeTax: string | null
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


function mapRow(row: AccountDto): ReportRow {
  return {
    code: row.accountCode,
    name: row.accountName,
    reportGroup: row.reportGroup,
    amountMinor: decimalToMinor(row.amount),
  }
}

function mapMetadata({ entity, branch, currency, journalCount, subtotals, mappingIncomplete, unmappedAccountCount }: ReportDto) {
  return {
    entity,
    branch,
    mappingIncomplete,
    unmappedAccountCount,
    currency,
    journalCount,
    subtotals: subtotals.map(({ amount, ...group }) => ({ ...group, amountMinor: decimalToMinor(amount) })),
  }
}

export async function getProfitLoss(dateFrom: string, dateTo: string, signal?: AbortSignal, branchId?: number): Promise<ProfitLossReport> {
  validateReportDate(dateFrom)
  validateReportDate(dateTo)
  if (dateFrom > dateTo) throw new Error('Tanggal mulai tidak boleh melebihi tanggal akhir.')
  if (USE_MOCK_API) return calculateProfitLoss(readStore(), dateFrom, dateTo, ENTITY_NAME)

  const { data } = await publicApi.get<ProfitLossDto>('/reports/profit-loss', {
    params: { dateFrom, dateTo, branchId },
    signal,
  })
  return {
    ...mapMetadata(data),
    dateFrom: data.dateFrom,
    dateTo: data.dateTo,
    revenue: data.revenue.map(mapRow),
    expenses: data.expenses.map(mapRow),
    totalRevenueMinor: decimalToMinor(data.totalRevenue),
    totalExpensesMinor: decimalToMinor(data.totalExpenses),
    grossProfitMinor: data.grossProfit === null ? null : decimalToMinor(data.grossProfit),
    operatingProfitMinor: data.operatingProfit === null ? null : decimalToMinor(data.operatingProfit),
    profitBeforeTaxMinor: data.profitBeforeTax == null ? null : decimalToMinor(data.profitBeforeTax),
    profitMinor: decimalToMinor(data.profit),
  }
}

export async function getBalanceSheet(asOf: string, signal?: AbortSignal, branchId?: number): Promise<BalanceSheetReport> {
  validateReportDate(asOf)
  if (USE_MOCK_API) return calculateBalanceSheet(readStore(), asOf, ENTITY_NAME)

  const { data } = await publicApi.get<BalanceSheetDto>('/reports/balance-sheet', {
    params: { asOf, branchId },
    signal,
  })
  return {
    ...mapMetadata(data),
    asOf: data.asOf,
    assets: data.assets.map(mapRow),
    liabilities: data.liabilities.map(mapRow),
    equity: data.equity.map(mapRow),
    totalAssetsMinor: decimalToMinor(data.totalAssets),
    totalLiabilitiesMinor: decimalToMinor(data.totalLiabilities),
    recordedEquityMinor: decimalToMinor(data.recordedEquity),
    unclosedEarningsMinor: decimalToMinor(data.unclosedEarnings),
    totalEquityMinor: decimalToMinor(data.totalEquity),
    liabilitiesAndEquityMinor: decimalToMinor(data.liabilitiesAndEquity),
    differenceMinor: decimalToMinor(data.difference),
    isBalanced: data.isBalanced,
  }
}
