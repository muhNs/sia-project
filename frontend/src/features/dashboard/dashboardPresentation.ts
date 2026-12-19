import { decimalToMinor } from '@/shared/money'
import type { DashboardReason, WidgetStatus } from './types/dashboard.types'

const monthFormat = new Intl.DateTimeFormat('id-ID', { timeZone: 'UTC', month: 'long', year: 'numeric' })
const shortMonthFormat = new Intl.DateTimeFormat('id-ID', { timeZone: 'UTC', month: 'short' })
const dayFormat = new Intl.DateTimeFormat('id-ID', { timeZone: 'UTC', day: 'numeric', month: 'short', year: 'numeric' })
export const compactAmount = new Intl.NumberFormat('id-ID', { notation: 'compact', maximumFractionDigits: 2 })
const shareFormat = new Intl.NumberFormat('id-ID', { maximumFractionDigits: 2 })

export function isDashboardPeriod(value: string): boolean {
  return /^\d{4}-(0[1-9]|1[0-2])$/.test(value) && !value.startsWith('0000-')
}

export function monthLabel(period: string, short = false): string {
  const date = new Date(`${period.slice(0, 7)}-01T00:00:00Z`)
  return (short ? shortMonthFormat : monthFormat).format(date)
}

export function dateLabel(date: string): string {
  return dayFormat.format(new Date(`${date}T00:00:00Z`))
}

export function formatCurrency(value: string | null): string {
  if (value === null) return '—'
  const [whole, cents] = value.replace(/^-/, '').split('.')
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, '.')
  const fraction = cents && cents !== '00' ? `,${cents}` : ''
  return `${value.startsWith('-') ? '−' : ''}Rp ${grouped}${fraction}`
}

export function formatShare(value: string): string {
  return `${shareFormat.format(Number(value))}%`
}

export function percentageWidth(value: string): number {
  return Math.min(100, Math.max(0, Number(value)))
}

const reasonLabels: Record<DashboardReason, string> = {
  CASH_MAPPING_REQUIRED: 'Pemetaan akun kas belum dikonfirmasi.',
  HISTORY_BEFORE_CUTOVER: 'Periode ini sebelum awal cakupan pembukuan.',
  HISTORY_BEFORE_FIRST_POSTED: 'Periode ini sebelum jurnal terposting pertama.',
  NO_POSTED_HISTORY: 'Belum ada riwayat jurnal terposting.',
  COVERAGE_STARTS_MID_PERIOD: 'Cakupan data dimulai di tengah periode.',
  COMPARISON_COVERAGE_UNVERIFIED: 'Cakupan periode pembanding belum terverifikasi.',
  COMPARISON_LENGTH_MISMATCH: 'Jumlah hari pada periode pembanding berbeda.',
  NON_POSITIVE_BASE: 'Persentase tidak tersedia karena nilai pembanding nol atau negatif.',
  NO_MATCHING_TRANSACTIONS: 'Tidak ada transaksi yang cocok dengan filter.',
  NO_AI_ACTIVITY: 'Belum ada pembaruan sesi AI.',
  AI_ACTIVITY_FEED_UNAVAILABLE: 'Riwayat pembaruan sesi AI belum tersedia.',
}

export function widgetMessage(widget: WidgetStatus, emptyText = 'Belum ada data pada periode ini.'): string {
  if (widget.reasonCode && reasonLabels[widget.reasonCode]) return reasonLabels[widget.reasonCode]
  switch (widget.status) {
    case 'PARTIAL_DATA': return 'Data tersedia untuk sebagian periode.'
    case 'MISSING_MAPPING': return 'Pemetaan akun belum tersedia.'
    case 'NOT_SUPPORTED':
    case 'UNDEFINED': return 'Data belum tersedia.'
    default: return emptyText
  }
}

export function canPlotAmount(value: string | null) {
  if (value === null) return true
  const minor = decimalToMinor(value)
  return minor <= BigInt(Number.MAX_SAFE_INTEGER) && minor >= -BigInt(Number.MAX_SAFE_INTEGER)
}

export function linePath(points: Array<{ x: number; y: number | null }>): string {
  return points.map((point, index) => {
    if (point.y === null) return ''
    const start = index === 0 || points[index - 1].y === null
    return `${start ? 'M' : 'L'} ${point.x} ${point.y}`
  }).join(' ')
}
