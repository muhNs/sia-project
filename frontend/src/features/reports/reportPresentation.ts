import { formatLedgerCurrency } from '@/features/ledger/ledger.format'
import { minorToDecimal } from '@/shared/money'
import type { BranchSummary } from '@/features/branches/types/branch.types'
import type { BalanceSheetReport, ProfitLossReport, ReportAmountMinor, ReportRow, ReportSubtotal } from './types/report.types'

interface ReportAmount {
  label: string
  amountMinor: ReportAmountMinor | null
}

interface ReportSection {
  key: string
  title: string
  rows: ReportRow[]
  totals: ReportAmount[]
}

export interface ReportDocumentData {
  heading: string
  branch?: BranchSummary
  title: string
  period: string
  sections: ReportSection[]
  totals: ReportAmount[]
  mappingWarning?: string
  balanceStatus?: string
}

const dateFormatter = new Intl.DateTimeFormat('id-ID', {
  day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC',
})

function reportDate(date: string): string {
  return dateFormatter.format(new Date(date + 'T00:00:00Z'))
}

export function reportGroupLabel(group: string): string {
  if (group === 'HPP') return 'Harga Pokok Penjualan (HPP)'
  return group.toLowerCase().replaceAll('_', ' ').replace(/^./, char => char.toUpperCase())
}

export function reportDecimal(amountMinor: ReportAmountMinor | null): string {
  return amountMinor == null ? '' : minorToDecimal(amountMinor)
}

export function reportRupiah(amountMinor: ReportAmountMinor | null): string {
  return amountMinor == null ? '—' : formatLedgerCurrency(minorToDecimal(amountMinor))
}

function groupSection(key: string, title: string, rows: ReportRow[], subtotal?: ReportSubtotal): ReportSection {
  return { key, title, rows, totals: subtotal ? [{ label: 'Subtotal ' + title, amountMinor: subtotal.amountMinor }] : [] }
}

function reportGroupSections(groups: string[], rows: ReportRow[], subtotals: ReportSubtotal[]): ReportSection[] {
  return groups.flatMap((group) => {
    const groupRows = rows.filter((row) => row.reportGroup === group)
    const subtotal = subtotals.find((item) => item.reportGroup === group)
    return groupRows.length || subtotal ? [groupSection(group, reportGroupLabel(group), groupRows, subtotal)] : []
  })
}

function unmappedSections(rows: ReportRow[], subtotals: ReportSubtotal[]) {
  return subtotals.filter((group) => group.reportGroup === 'BELUM_DIPETAKAN').map((group) => groupSection(
    group.category + ':BELUM_DIPETAKAN',
    'Belum dipetakan · ' + ({ ASSET: 'Aset', LIABILITY: 'Liabilitas', EQUITY: 'Ekuitas', REVENUE: 'Pendapatan', EXPENSE: 'Beban' })[group.category],
    rows.filter((row) => row.reportGroup === 'BELUM_DIPETAKAN' && (!row.category || row.category === group.category)),
    group,
  ))
}

function metadata(data: ProfitLossReport | BalanceSheetReport) {
  return {
    heading: data.branch?.name ?? data.entity,
    branch: data.branch,
    mappingWarning: data.mappingIncomplete ? 'Pemetaan belum lengkap (' + (data.unmappedAccountCount ?? 0) + ' akun).' : undefined,
  }
}

export function profitLossDocument(data: ProfitLossReport): ReportDocumentData {
  const revenue = data.revenue.map((row) => ({ ...row, category: 'REVENUE' as const }))
  const expenses = data.expenses.map((row) => ({ ...row, category: 'EXPENSE' as const }))
  const rows = [...revenue, ...expenses]
  const subtotals = data.subtotals ?? []
  const groups = (values: string[]) => reportGroupSections(values, rows, subtotals)
  const sections: ReportSection[] = subtotals.length ? [
    ...groups(['PENJUALAN_BERSIH', 'HPP']),
    { key: 'gross', title: '', rows: [], totals: [{ label: 'Laba Kotor', amountMinor: data.grossProfitMinor ?? null }] },
    ...groups(['PENGHASILAN_OPERASIONAL_LAIN', 'BEBAN_OPERASIONAL']),
    { key: 'operating', title: '', rows: [], totals: [{ label: 'Laba Operasional', amountMinor: data.operatingProfitMinor ?? null }] },
    ...groups(['PENGHASILAN_LAIN', 'BEBAN_KEUANGAN', 'BEBAN_LAIN']),
    { key: 'beforeTax', title: '', rows: [], totals: [{ label: 'Laba Sebelum Pajak', amountMinor: data.profitBeforeTaxMinor ?? null }] },
    ...groups(['BEBAN_PAJAK_PENGHASILAN']),
    ...unmappedSections(rows, subtotals),
  ] : [groupSection('revenue', 'Pendapatan', revenue), groupSection('expenses', 'Beban', expenses)]
  return {
    ...metadata(data),
    title: 'Laporan Laba Rugi',
    period: 'Periode ' + reportDate(data.dateFrom) + ' – ' + reportDate(data.dateTo),
    sections,
    totals: [
      { label: 'Total Pendapatan', amountMinor: data.totalRevenueMinor },
      { label: 'Total Beban', amountMinor: data.totalExpensesMinor },
      { label: 'Laba / Rugi Bersih', amountMinor: data.profitMinor },
    ],
  }
}

export function balanceSheetDocument(data: BalanceSheetReport): ReportDocumentData {
  const subtotals = data.subtotals ?? []
  const sections: ReportSection[] = []
  const groups = [
    { key: 'ASSET', title: 'Aset', rows: data.assets, order: ['ASET_LANCAR', 'ASET_TIDAK_LANCAR'],
      totals: [{ label: 'Total Aset', amountMinor: data.totalAssetsMinor }] },
    { key: 'LIABILITY', title: 'Liabilitas', rows: data.liabilities, order: ['LIABILITAS_JANGKA_PENDEK', 'LIABILITAS_JANGKA_PANJANG'],
      totals: [{ label: 'Total Liabilitas', amountMinor: data.totalLiabilitiesMinor }] },
    { key: 'EQUITY', title: 'Ekuitas', rows: data.equity, order: ['MODAL', 'SALDO_LABA', 'EKUITAS_LAIN'],
      totals: [
        { label: 'Ekuitas Tercatat', amountMinor: data.recordedEquityMinor },
        { label: 'Laba / Rugi Belum Ditutup', amountMinor: data.unclosedEarningsMinor },
        { label: 'Total Ekuitas', amountMinor: data.totalEquityMinor },
      ] },
  ]
  for (const group of groups) {
    const categorySubtotals = subtotals.filter((subtotal) => subtotal.category === group.key)
    const categorized = reportGroupSections(group.order, group.rows, categorySubtotals)
    const unmapped = unmappedSections(group.rows, categorySubtotals)
    sections.push(...categorized, ...unmapped, {
      key: group.key, title: categorized.length || unmapped.length ? '' : group.title,
      rows: categorized.length || unmapped.length ? [] : group.rows, totals: group.totals,
    })
  }
  return {
    ...metadata(data),
    title: 'Laporan Posisi Keuangan / Neraca',
    period: 'Posisi per ' + reportDate(data.asOf),
    sections,
    totals: [
      { label: 'Total Liabilitas dan Ekuitas', amountMinor: data.liabilitiesAndEquityMinor },
      { label: 'Selisih Neraca', amountMinor: data.differenceMinor },
    ],
    balanceStatus: data.isBalanced ? 'Seimbang' : 'Belum seimbang',
  }
}
