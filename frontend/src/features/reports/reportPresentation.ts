import { formatLedgerCurrency } from '@/features/ledger/ledger.format'
import { minorToDecimal } from '@/shared/money'
import type { BranchSummary } from '@/features/branches/types/branch.types'
import type { BalanceSheetReport, ProfitLossReport, ReportAmountMinor, ReportCategory, ReportRow, ReportSubtotal } from './types/report.types'

interface ReportAmount {
  label: string
  amountMinor: ReportAmountMinor | null
}

interface ReportSection {
  key: string
  title: string
  categoryHeading?: string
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
  percentageBase?: ReportAmountMinor
  mappingWarning?: string
  balanceStatus?: string
}

const dateFormatter = new Intl.DateTimeFormat('id-ID', {
  day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC',
})

function reportDate(date: string): string {
  return dateFormatter.format(new Date(date + 'T00:00:00Z'))
}

function reportGroupLabel(group: string): string {
  if (group === 'HPP') return 'Harga Pokok Penjualan (HPP)'
  return group.toLowerCase().replaceAll('_', ' ').replace(/^./, char => char.toUpperCase())
}

export function reportDecimal(amountMinor: ReportAmountMinor | null): string {
  return amountMinor == null ? '' : minorToDecimal(amountMinor)
}

export function reportRupiah(amountMinor: ReportAmountMinor | null): string {
  return amountMinor == null ? '—' : formatLedgerCurrency(minorToDecimal(amountMinor))
}

const percentageFormatter = new Intl.NumberFormat('id-ID')

export function reportPercentage(amountMinor: ReportAmountMinor | null, base: ReportAmountMinor): string | null {
  if (amountMinor == null || BigInt(base) === 0n) return null

  const amount = BigInt(amountMinor)
  const revenue = BigInt(base)
  const denominator = revenue < 0n ? -revenue : revenue
  const numerator = (amount < 0n ? -amount : amount) * 1000n
  const tenths = (numerator + denominator / 2n) / denominator
  const sign = tenths !== 0n && (amount < 0n) !== (revenue < 0n) ? '−' : ''
  const fraction = tenths % 10n
  return `${sign}${percentageFormatter.format(tenths / 10n)}${fraction ? ',' + fraction : ''}%`
}

const categoryLabels: Record<ReportCategory, string> = {
  ASSET: 'Aset', LIABILITY: 'Liabilitas', EQUITY: 'Ekuitas', REVENUE: 'Pendapatan', EXPENSE: 'Beban',
}

function reportGroupSection({ category, reportGroup, amountMinor }: ReportSubtotal, rows: ReportRow[]): ReportSection {
  const title = reportGroup === 'BELUM_DIPETAKAN'
    ? `Belum dipetakan · ${categoryLabels[category]}`
    : reportGroupLabel(reportGroup)
  return {
    key: `${category}:${reportGroup}`,
    title,
    rows: rows.filter(row => row.reportGroup === reportGroup && row.amountMinor !== 0n && row.amountMinor !== 0),
    totals: [{ label: 'Subtotal ' + title, amountMinor }],
  }
}

export function reportRowKey(row: ReportRow): string {
  return row.code === null ? 'inactive' : `account:${row.code}`
}

function metadata(data: ProfitLossReport | BalanceSheetReport) {
  return {
    heading: data.branch?.name ?? data.entity,
    branch: data.branch,
    mappingWarning: data.mappingIncomplete ? 'Pemetaan belum lengkap (' + (data.unmappedAccountCount ?? 0) + ' akun).' : undefined,
  }
}

function profitLossSections(data: ProfitLossReport): ReportSection[] {
  const rowsByCategory = { REVENUE: data.revenue, EXPENSE: data.expenses }
  const groups = new Map<string, ReportSection>()
  for (const subtotal of data.subtotals ?? []) {
    const { category } = subtotal
    if (category !== 'REVENUE' && category !== 'EXPENSE') continue
    const section = reportGroupSection(subtotal, rowsByCategory[category])
    groups.set(section.key, section)
  }

  const sales = groups.get('REVENUE:PENJUALAN')
  const hpp = groups.get('EXPENSE:HPP')
  const operating = groups.get('EXPENSE:BEBAN_OPERASIONAL')
  const additional = [...groups.values()].filter(section =>
    section !== sales && section !== hpp && section !== operating &&
    (section.rows.length > 0 || BigInt(section.totals[0].amountMinor ?? 0) !== 0n),
  )

  const sections: ReportSection[] = []
  if (sales) {
    const extraRevenue = BigInt(sales.totals[0].amountMinor ?? 0) !== BigInt(data.totalRevenueMinor) ||
      additional.some(section => section.key.startsWith('REVENUE:'))
    const title = extraRevenue ? 'Penjualan' : 'Pendapatan'
    sections.push({ ...sales, title, totals: [{ ...sales.totals[0], label: `Total ${title}` }] })
  }
  if (hpp) sections.push({ ...hpp, title: 'HPP / COGS', totals: [{ ...hpp.totals[0], label: 'Total HPP' }] })
  if (data.subtotals === undefined && data.revenue.length) {
    sections.push({ key: 'REVENUE', title: 'Pendapatan', rows: data.revenue,
      totals: [{ label: 'Total Pendapatan', amountMinor: data.totalRevenueMinor }] })
  }

  sections.push({ key: 'gross', title: '', rows: [], totals: [{ label: 'Laba Kotor', amountMinor: data.grossProfitMinor ?? null }] })
  if (operating) {
    sections.push({ ...operating, title: 'Beban Operasional',
      totals: [{ ...operating.totals[0], label: 'Total Beban Operasional' }] })
  }
  if (data.subtotals === undefined && data.expenses.length) {
    sections.push({ key: 'EXPENSE', title: 'Beban Operasional', rows: data.expenses,
      totals: [{ label: 'Total Beban Operasional', amountMinor: data.totalExpensesMinor }] })
  }
  return [
    ...sections,
    ...additional,
  ]
}

export function profitLossDocument(data: ProfitLossReport, showPercentage = true): ReportDocumentData {
  return {
    ...metadata(data),
    title: 'Laporan Laba Rugi',
    period: 'Periode ' + reportDate(data.dateFrom) + ' – ' + reportDate(data.dateTo),
    sections: profitLossSections(data),
    totals: [{ label: 'Laba / Rugi Bersih', amountMinor: data.profitMinor }],
    percentageBase: showPercentage ? data.totalRevenueMinor : undefined,
  }
}

export function balanceSheetDocument(data: BalanceSheetReport): ReportDocumentData {
  const categories: { key: ReportCategory; rows: ReportRow[]; totals: ReportAmount[] }[] = [
    { key: 'ASSET', rows: data.assets,
      totals: [{ label: 'Total Aset', amountMinor: data.totalAssetsMinor }] },
    { key: 'LIABILITY', rows: data.liabilities,
      totals: [{ label: 'Total Liabilitas', amountMinor: data.totalLiabilitiesMinor }] },
    { key: 'EQUITY', rows: data.equity,
      totals: [
        { label: 'Ekuitas Tercatat', amountMinor: data.recordedEquityMinor },
        { label: 'Laba / Rugi Belum Ditutup', amountMinor: data.unclosedEarningsMinor },
        { label: 'Total Ekuitas', amountMinor: data.totalEquityMinor },
      ] },
  ]
  const sections = categories.flatMap<ReportSection>(({ key, rows, totals }) => {
    const groups = data.subtotals?.filter(subtotal => subtotal.category === key)
      .map((subtotal, index) => ({
        ...reportGroupSection(subtotal, rows),
        categoryHeading: index === 0 ? categoryLabels[key] : undefined,
      })) ?? []
    const mockRows = data.subtotals === undefined ? rows : []
    return [...groups, { key, title: mockRows.length ? categoryLabels[key] : '', rows: mockRows, totals }]
  })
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
