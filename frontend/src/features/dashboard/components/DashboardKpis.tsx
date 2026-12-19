import { useId } from 'react'
import { ArrowDownRight, ArrowUpRight, Minus } from 'lucide-react'
import { canPlotAmount, formatCurrency, formatShare, linePath, monthLabel, widgetMessage } from '../dashboardPresentation'
import type { DashboardResponse, Kpi } from '../types/dashboard.types'

const cards = [
  { key: 'totalRevenue', label: 'Total Pendapatan' },
  { key: 'totalExpenses', label: 'Total Pengeluaran' },
  { key: 'netProfit', label: 'Laba Bersih' },
  { key: 'cashBalance', label: 'Saldo Kas' },
] as const

function Sparkline({ points }: { points: Kpi['sparkline'] }) {
  const gradientId = useId()
  const knownValues = points.flatMap(point => point.value === null ? [] : [Number(point.value)])
  if (!knownValues.length) return null
  if (!points.every(point => canPlotAmount(point.value))) return <details className="shrink-0 text-xs text-slate-600"><summary>Tren bulanan</summary>
    {points.map(point => <p key={point.period}>{monthLabel(point.period)} · {formatCurrency(point.value)}</p>)}</details>

  const low = Math.min(...knownValues)
  const high = Math.max(...knownValues)
  const coords = points.map((point, index) => ({
    x: 4 + index * 108 / Math.max(1, points.length - 1),
    y: point.value === null ? null : high === low ? 22 : 37 - (Number(point.value) - low) * 31 / (high - low),
  }))
  const trend = linePath(coords)
  const area = coords.every(point => point.y !== null)
    ? `${trend} L ${coords.at(-1)?.x} 42 L ${coords[0].x} 42 Z`
    : ''

  return (
    <svg aria-hidden="true" viewBox="0 0 116 44" className="dashboard-sparkline h-10 w-[86px] shrink-0 sm:w-[100px]">
      <defs>
        <linearGradient id={gradientId} x1="0" x2="0" y1="0" y2="1" gradientUnits="objectBoundingBox">
          <stop offset="0%" stopColor="#5847ff" stopOpacity=".22" />
          <stop offset="100%" stopColor="#5847ff" stopOpacity=".035" />
        </linearGradient>
      </defs>
      {area && <path d={area} fill={`url(#${gradientId})`} />}
      <path d={trend} fill="none" stroke="#5949fe" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
      {coords.map((point, index) => point.y !== null && coords[index - 1]?.y == null && coords[index + 1]?.y == null
        ? <circle key={point.x} cx={point.x} cy={point.y} r="2" fill="#5949fe" />
        : null)}
    </svg>
  )
}

function KpiCard({ label, data, comparisonPeriod, expense }: {
  label: string; data: Kpi; comparisonPeriod: string; expense: boolean
}) {
  const { comparison } = data
  const direction = comparison.direction
  const positive = expense ? direction === 'DOWN' : direction === 'UP'
  const Icon = direction === 'UP' ? ArrowUpRight : direction === 'DOWN' ? ArrowDownRight : Minus
  let change = comparison.changePct !== null ? formatShare(comparison.changePct) : null
  if (change === null && comparison.delta !== null) change = formatCurrency(comparison.delta)
  const previous = monthLabel(comparisonPeriod)
  const showComparison = data.value !== null && change !== null
  const message = data.value === null || data.status === 'PARTIAL_DATA' ? widgetMessage(data) : ''
  const tone = direction === 'FLAT' || direction === null ? 'bg-slate-100 text-slate-700'
    : positive ? 'bg-emerald-50 text-emerald-800' : 'bg-rose-50 text-rose-800'
  const comparisonText = showComparison ? `vs ${previous}` : 'Perbandingan belum tersedia'

  return (
    <article className="relative min-w-0 rounded-2xl border border-[#e3e8f3] bg-white p-4 shadow-xs">
      <div className="flex flex-wrap items-start justify-between gap-x-2 gap-y-1">
        <h2 className="pt-0.5 text-[11px] font-semibold tracking-wide text-slate-600 uppercase">{label}</h2>
        {showComparison && (
          <span
            title={comparison.reasonCode ? widgetMessage(comparison) : undefined}
            className={`inline-flex max-w-full items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-bold tabular-nums ${tone}`}
          >
            <Icon size={13} className="shrink-0" aria-hidden="true" />
            <span className="wrap-anywhere">{direction === 'UP' ? '+' : ''}{change}</span>
          </span>
        )}
      </div>
      <p className="mt-1 wrap-anywhere text-[clamp(1.2rem,3cqi,1.6rem)] leading-tight font-bold tracking-tight text-[#12152e] tabular-nums">
        {formatCurrency(data.value)}
      </p>
      <div className="mt-1 flex items-center justify-between gap-1.5">
        <div className="min-w-0 text-xs text-slate-600">
          {message || (
            <p title={showComparison ? undefined : widgetMessage(comparison, 'Perbandingan belum tersedia.')}>
              {comparisonText}
            </p>
          )}
        </div>
        <Sparkline points={data.sparkline} />
      </div>
    </article>
  )
}

export function DashboardKpis({ data, comparisonPeriod }: { data: DashboardResponse['kpis']; comparisonPeriod: string }) {
  return (
    <section aria-label="Ringkasan keuangan" className="dashboard-kpis grid gap-3">
      {cards.map(({ key, label }) => (
        <KpiCard key={key} label={label} data={data[key]} comparisonPeriod={comparisonPeriod} expense={key === 'totalExpenses'} />
      ))}
    </section>
  )
}
