import type { BalanceSheetReport, ProfitLossReport, ReportCategory, ReportRow, ReportSubtotal } from './types/report.types'

interface ReportAmount {
  label: string
  amountMinor: number
}

interface ReportSection {
  category: ReportCategory
  title: string
  rows: ReportRow[]
  subtotals: ReportSubtotal[]
  adjustments?: ReportAmount[]
  total: ReportAmount
}

export interface ReportDocumentData {
  entity: string
  title: string
  period: string
  sections: ReportSection[]
  totals: ReportAmount[]
  balanceStatus?: string
}

const dateFormatter = new Intl.DateTimeFormat('id-ID', {
  day: 'numeric',
  month: 'long',
  year: 'numeric',
  timeZone: 'UTC',
})

function reportDate(date: string): string {
  return dateFormatter.format(new Date(`${date}T00:00:00Z`))
}

export function reportGroupLabel(group: string): string {
  if (group === 'HPP') return 'Harga Pokok Penjualan'
  return group.toLowerCase().replaceAll('_', ' ').replace(/^./, char => char.toUpperCase())
}

export function reportDecimal(amountMinor: number): string {
  // Keep hundredths exact even when the equivalent rupiah number loses precision.
  const digits = String(Math.abs(amountMinor)).padStart(3, '0')
  const sign = amountMinor < 0 ? '-' : ''
  return `${sign}${digits.slice(0, -2)}.${digits.slice(-2)}`
}

export function reportRupiah(amountMinor: number): string {
  const [whole, cents] = reportDecimal(Math.abs(amountMinor)).split('.')
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, '.')
  const sign = amountMinor < 0 ? '-' : ''
  const fraction = cents === '00' ? '' : `,${cents}`
  return `${sign}Rp ${grouped}${fraction}`
}

function withSubtotals(sections: Omit<ReportSection, 'subtotals'>[], subtotals: ReportSubtotal[] = []): ReportSection[] {
  return sections.map(section => ({
    ...section,
    subtotals: subtotals.filter(subtotal => subtotal.category === section.category),
  }))
}

export function profitLossDocument(data: ProfitLossReport): ReportDocumentData {
  const totals: ReportAmount[] = []
  if (data.grossProfitMinor != null) {
    totals.push({ label: 'Laba / Rugi Kotor', amountMinor: data.grossProfitMinor })
  }
  if (data.operatingProfitMinor != null) {
    totals.push({ label: 'Laba / Rugi Operasional', amountMinor: data.operatingProfitMinor })
  }
  totals.push({ label: 'Laba / Rugi Bersih', amountMinor: data.profitMinor })

  return {
    entity: data.entity,
    title: 'Laporan Laba Rugi',
    period: `Periode ${reportDate(data.dateFrom)} – ${reportDate(data.dateTo)}`,
    sections: withSubtotals([
      {
        category: 'REVENUE',
        title: 'Pendapatan',
        rows: data.revenue,
        total: { label: 'Total Pendapatan', amountMinor: data.totalRevenueMinor },
      },
      {
        category: 'EXPENSE',
        title: 'Beban',
        rows: data.expenses,
        total: { label: 'Total Beban', amountMinor: data.totalExpensesMinor },
      },
    ], data.subtotals),
    totals,
  }
}

export function balanceSheetDocument(data: BalanceSheetReport): ReportDocumentData {
  return {
    entity: data.entity,
    title: 'Laporan Posisi Keuangan / Neraca',
    period: `Posisi per ${reportDate(data.asOf)}`,
    sections: withSubtotals([
      {
        category: 'ASSET',
        title: 'Aset',
        rows: data.assets,
        total: { label: 'Total Aset', amountMinor: data.totalAssetsMinor },
      },
      {
        category: 'LIABILITY',
        title: 'Liabilitas',
        rows: data.liabilities,
        total: { label: 'Total Liabilitas', amountMinor: data.totalLiabilitiesMinor },
      },
      {
        category: 'EQUITY',
        title: 'Ekuitas',
        rows: data.equity,
        adjustments: [
          { label: 'Ekuitas Tercatat', amountMinor: data.recordedEquityMinor },
          { label: 'Laba / Rugi Belum Ditutup', amountMinor: data.unclosedEarningsMinor },
        ],
        total: { label: 'Total Ekuitas', amountMinor: data.totalEquityMinor },
      },
    ], data.subtotals),
    totals: [
      { label: 'Total Liabilitas dan Ekuitas', amountMinor: data.liabilitiesAndEquityMinor },
      { label: 'Selisih Neraca', amountMinor: data.differenceMinor },
    ],
    balanceStatus: data.isBalanced ? 'Seimbang' : 'Belum seimbang',
  }
}
