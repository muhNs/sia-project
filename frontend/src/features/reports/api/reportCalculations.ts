import { addMinor } from '@/shared/money'
import type { BalanceSheetReport, ProfitLossReport, ReportRow, ReportSource } from '../types/report.types'

export function validateReportDate(value: string) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) throw new Error('Tanggal laporan tidak valid.')
  const date = new Date(`${value}T00:00:00Z`)
  if (!Number.isFinite(date.getTime()) || date.toISOString().slice(0, 10) !== value) throw new Error('Tanggal laporan tidak valid.')
}

type MockReportRow = ReportRow & {
  code: string
  amountMinor: number
  status: ReportSource['accounts'][number]['status']
}

function aggregate(source: ReportSource, acceptsDate: (date: string) => boolean) {
  const accounts = new Map(source.accounts.map(account => [account.id, account]))
  const balances = new Map<number, number>()
  const journals = source.journals.filter(journal => journal.status === 'POSTED' && acceptsDate(journal.transactionDate))
  let profitLossJournalCount = 0
  for (const journal of journals) {
    let affectsProfitLoss = false
    for (const line of journal.lines) {
      const account = accounts.get(line.accountId)
      if (!account) throw new Error(`Akun historis ${line.accountId} tidak ditemukan; laporan tidak dapat dihitung.`)
      if (account.group === 'REVENUE' || account.group === 'EXPENSE') affectsProfitLoss = true
      const amount = addMinor(line.debitMinor, -line.creditMinor)
      balances.set(line.accountId, addMinor(balances.get(line.accountId) ?? 0, amount))
    }
    if (affectsProfitLoss) profitLossJournalCount += 1
  }
  function rows(group: ReportSource['accounts'][number]['group']): MockReportRow[] {
    const sign = group === 'ASSET' || group === 'EXPENSE' ? 1 : -1
    return source.accounts.filter(account => account.group === group && balances.has(account.id)).map(account => ({
      code: account.code, name: account.name, status: account.status,
      amountMinor: (balances.get(account.id) ?? 0) * sign,
    })).sort((a, b) => a.code.localeCompare(b.code))
  }
  return { rows, journalCount: journals.length, profitLossJournalCount }
}
const sum = (rows: MockReportRow[]) => rows.reduce((total, row) => addMinor(total, row.amountMinor), 0)

function visibleMockRows(rows: MockReportRow[]): ReportRow[] {
  const visible = rows.filter(row => row.amountMinor !== 0 && row.status !== 'INACTIVE')
  const inactiveBalance = sum(rows.filter(row => row.status === 'INACTIVE'))
  return inactiveBalance === 0 ? visible : [
    ...visible, { code: null, name: 'Saldo Akun Nonaktif', amountMinor: inactiveBalance },
  ]
}

export function calculateProfitLoss(source: ReportSource, dateFrom: string, dateTo: string, entity: string): ProfitLossReport {
  validateReportDate(dateFrom)
  validateReportDate(dateTo)
  if (dateFrom > dateTo) throw new Error('Tanggal mulai tidak boleh melebihi tanggal akhir.')
  const data = aggregate(source, date => date >= dateFrom && date <= dateTo)
  const revenue = data.rows('REVENUE')
  const expenses = data.rows('EXPENSE')
  const totalRevenueMinor = sum(revenue)
  const totalExpensesMinor = sum(expenses)
  return {
    entity, dateFrom, dateTo, journalCount: data.profitLossJournalCount,
    revenue: visibleMockRows(revenue), expenses: visibleMockRows(expenses),
    totalRevenueMinor, totalExpensesMinor, profitMinor: addMinor(totalRevenueMinor, -totalExpensesMinor),
    grossProfitMinor: revenue.length > 0 ? totalRevenueMinor : null,
  }
}

export function calculateBalanceSheet(source: ReportSource, asOf: string, entity: string): BalanceSheetReport {
  validateReportDate(asOf)
  const data = aggregate(source, date => date <= asOf)
  const assets = data.rows('ASSET')
  const liabilities = data.rows('LIABILITY')
  const equity = data.rows('EQUITY')
  const totalAssetsMinor = sum(assets)
  const totalLiabilitiesMinor = sum(liabilities)
  const recordedEquityMinor = sum(equity)
  // Only the residual of income/expense accounts is added. Closing entries already
  // transferred to equity reduce this residual, so retained earnings are not doubled.
  const unclosedEarningsMinor = addMinor(sum(data.rows('REVENUE')), -sum(data.rows('EXPENSE')))
  const totalEquityMinor = addMinor(recordedEquityMinor, unclosedEarningsMinor)
  const liabilitiesAndEquityMinor = addMinor(totalLiabilitiesMinor, totalEquityMinor)
  const differenceMinor = addMinor(totalAssetsMinor, -liabilitiesAndEquityMinor)
  return {
    entity, asOf, journalCount: data.journalCount,
    assets: visibleMockRows(assets), liabilities: visibleMockRows(liabilities), equity: visibleMockRows(equity),
    totalAssetsMinor, totalLiabilitiesMinor, recordedEquityMinor, unclosedEarningsMinor,
    totalEquityMinor, liabilitiesAndEquityMinor, differenceMinor, isBalanced: differenceMinor === 0,
  }
}
