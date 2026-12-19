import { canPlotAmount, compactAmount, formatCurrency, formatShare, percentageWidth, widgetMessage } from '../dashboardPresentation'
import type { Breakdown } from '../types/dashboard.types'
import { DashboardCard, WidgetNotice } from './DashboardCard'

const colors = ['#5948ff', '#7783ff', '#86b7fb', '#8de5bc', '#c6bfff', '#a6ddea']

function groupColor(index: number) {
  return colors[index % colors.length]
}

function DonutChart({ items, totalAmount, selectedGroupId }: Breakdown) {
  let position = 0
  const sum = items.reduce((total, item) => total + Number(item.amount), 0)
  const highlight = items.some(item => item.id === selectedGroupId)
  const segments: string[] = []
  for (const [index, item] of items.entries()) {
    const amount = Number(item.amount)
    if (amount <= 0) continue
    const start = position
    position += amount / sum * 100
    const color = highlight && selectedGroupId !== item.id ? '#e3e8f4' : groupColor(index)
    segments.push(`${color} ${start}% ${position}%`)
  }

  return (
    <div className="dashboard-donut">
      <div
        className="dashboard-donut-ring relative mx-auto grid aspect-square w-32 shrink-0 place-items-center rounded-full"
        style={{ background: `conic-gradient(${segments.join(', ')})` }}
      >
        <div className="absolute inset-[14%] grid content-center rounded-full bg-white px-1 text-center">
          <span className="text-sm font-bold text-[#151934]" title={formatCurrency(totalAmount)}>
            <span className="sr-only">{formatCurrency(totalAmount)}</span>
            <span aria-hidden="true">{totalAmount === null ? '—' : `Rp ${compactAmount.format(Number(totalAmount))}`}</span>
          </span>
          <span className="mt-0.5 text-[10px] text-slate-500">Total Beban</span>
        </div>
      </div>
      <ul className="min-w-0 space-y-1">
        {items.map((item, index) => (
          <li
            key={item.id}
            className={`grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-1 rounded-md px-0.5 py-1 text-xs ${item.id === selectedGroupId ? 'bg-indigo-50 font-semibold' : ''}`}
            title={formatCurrency(item.amount)}
          >
            <span className="size-2.5 rounded-full" style={{ backgroundColor: groupColor(index) }} aria-hidden="true" />
            <span className="wrap-anywhere text-slate-700">{item.label}<span className="sr-only">, {formatCurrency(item.amount)}</span></span>
            <span className="whitespace-nowrap font-semibold text-[#1b2242] tabular-nums">
              {item.sharePct !== null ? formatShare(item.sharePct) : '—'}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function BreakdownList({ items, renderMode, selectedGroupId }: Breakdown) {
  const maxAbsolute = Math.max(1e-2, ...items.map(item => Math.abs(Number(item.amount))))
  const signed = renderMode === 'SIGNED_BAR'
  const renderBars = signed || renderMode === 'BAR'

  return (
    <ul className="space-y-0.5">
      {items.map((item, index) => {
        const selected = selectedGroupId === item.id
        const negative = Number(item.amount) < 0
        const share = item.sharePct === null ? null : percentageWidth(item.sharePct)
        const width = signed ? Math.abs(Number(item.amount)) / maxAbsolute * 50 : (share ?? 0)
        return (
          <li
            key={item.id}
            className={`dashboard-breakdown-row grid items-center gap-x-2.5 gap-y-1 rounded-md px-2 py-1.5 text-xs ${renderBars ? 'dashboard-breakdown-bars' : ''} ${selected ? 'bg-indigo-50 font-semibold' : ''}`}
          >
            <span className="min-w-0 wrap-anywhere text-slate-800">{item.label}</span>
            {renderBars && (
              <span className="dashboard-breakdown-track relative block h-2.5 rounded-full bg-[#edf0f7]" aria-hidden="true">
                {signed && <span className="absolute inset-y-0 left-1/2 w-px bg-slate-400" />}
                <span
                  className="absolute inset-y-0 rounded-full"
                  style={{
                    left: `${signed ? negative ? 50 - width : 50 : 0}%`,
                    width: `${width}%`,
                    minWidth: width > 0 ? 2 : undefined,
                    backgroundColor: negative ? '#d75472' : groupColor(index),
                  }}
                />
              </span>
            )}
            <span className="whitespace-nowrap text-right font-semibold text-[#1b2242] tabular-nums">
              {formatCurrency(item.amount)}
            </span>
            {item.sharePct !== null && (
              <span className="text-right text-[11px] text-slate-600 tabular-nums">{formatShare(item.sharePct)}</span>
            )}
          </li>
        )
      })}
    </ul>
  )
}

export function BreakdownCard({ type, data }: { type: 'expense' | 'revenue'; data: Breakdown }) {
  const expense = type === 'expense'
  const canPlot = canPlotAmount(data.totalAmount) && data.items.every((item) => canPlotAmount(item.amount))
  return (
    <DashboardCard
      title={expense ? 'Komposisi Beban' : 'Pendapatan per Kategori'}
      subtitle={expense ? 'Rincian beban per kategori' : 'Kontribusi pendapatan berdasarkan kategori'}
      className={expense ? 'dashboard-expense' : 'dashboard-revenue'}
    >
      {data.items.length ? (
        <>
          {canPlot ? (data.renderMode === 'DONUT' ? <DonutChart {...data} /> : <BreakdownList {...data} />)
            : <dl className="space-y-2 text-sm">{data.items.map((item) => <div className="flex flex-wrap justify-between gap-2" key={item.id}><dt>{item.label}</dt><dd className="tabular-nums">{formatCurrency(item.amount)}</dd></div>)}</dl>}
          {data.status === 'PARTIAL_DATA' && <WidgetNotice inline>{widgetMessage(data)}</WidgetNotice>}
        </>
      ) : <WidgetNotice>{widgetMessage(data, expense ? 'Belum ada rincian beban.' : 'Belum ada rincian pendapatan.')}</WidgetNotice>}
    </DashboardCard>
  )
}
