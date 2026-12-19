import { useId } from 'react'
import { canPlotAmount, compactAmount, formatCurrency, linePath, monthLabel, widgetMessage } from '../dashboardPresentation'
import type { CashFlow, CashFlowPoint } from '../types/dashboard.types'
import { DashboardCard, WidgetNotice } from './DashboardCard'

const cashSeries = [
  { key: 'cashIn', label: 'Kas Masuk', color: '#5948ff' },
  { key: 'cashOut', label: 'Kas Keluar', color: '#cbd3e4' },
  { key: 'closingBalance', label: 'Saldo Kas', color: '#6150ff' },
] as const

const SIZE = { width: 560, height: 218, left: 56, right: 9, top: 10, bottom: 30 }

function chartScale(points: CashFlowPoint[]) {
  const numbers = points.flatMap(point => cashSeries.flatMap(series => {
    const amount = point[series.key]
    return amount === null ? [] : [Number(amount)]
  }))
  const minimum = Math.min(0, ...numbers)
  const maximum = Math.max(0, ...numbers)
  const target = (maximum - minimum) / 5 || 1
  const magnitude = 10 ** Math.floor(Math.log10(target))
  const multiplier = [1, 2, 2.5, 5, 10].find(value => magnitude * value >= target) ?? 10
  const step = Math.max(0.01, multiplier * magnitude)
  const low = Math.floor(minimum / step)
  const high = Math.max(low + 1, Math.ceil(maximum / step))
  const tickValues = Array.from({ length: high - low + 1 }, (_, index) => (high - index) * step)
  const plotHeight = SIZE.height - SIZE.top - SIZE.bottom
  const y = (value: number) => SIZE.top + (high * step - value) / ((high - low) * step) * plotHeight
  return { tickValues, y, hasValues: numbers.length > 0 }
}

function chartBar(value: string | null, x: number, width: number, y: (value: number) => number, color: string) {
  if (value === null) return null
  const valueY = y(Number(value))
  const baseline = y(0)
  return <rect x={x} y={Math.min(valueY, baseline)} width={width} height={Math.abs(valueY - baseline)} rx="2" fill={color} />
}

function CashFlowPlot({ points, scale }: { points: CashFlowPoint[]; scale: ReturnType<typeof chartScale> }) {
  const gradientId = useId()
  const { left, right, height, width } = SIZE
  const { tickValues, y } = scale
  const columnWidth = (width - left - right) / points.length
  const coords = points.map((point, index) => ({
    x: left + columnWidth * (index + 0.5),
    y: point.closingBalance === null ? null : y(Number(point.closingBalance)),
  }))
  const balanceLine = linePath(coords)
  const area = coords.every(point => point.y !== null)
    ? `${balanceLine} L ${coords.at(-1)?.x} ${y(0)} L ${coords[0].x} ${y(0)} Z`
    : ''
  const barWidth = Math.min(columnWidth * 0.31, 13)

  return (
    <div className="min-w-0 overflow-x-auto">
      <svg aria-hidden="true" viewBox={`0 0 ${width} ${height}`} className="block w-full min-w-[292px]">
        <defs>
          <linearGradient id={gradientId} x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor="#6453ff" stopOpacity=".18" />
            <stop offset="100%" stopColor="#6453ff" stopOpacity=".015" />
          </linearGradient>
        </defs>
        {tickValues.map(tick => (
          <g key={tick}>
            <text x={left - 7} y={y(tick) + 4} textAnchor="end" fontSize="11" fill="#57647c">{compactAmount.format(tick)}</text>
            <line x1={left} x2={width - right} y1={y(tick)} y2={y(tick)} stroke={tick === 0 ? '#d8deee' : '#e9edf6'} />
          </g>
        ))}
        {area && <path d={area} fill={`url(#${gradientId})`} />}
        {points.map((point, index) => (
          <g key={point.period}>
            <title>{`${monthLabel(point.period)} · Kas masuk ${formatCurrency(point.cashIn)} · Kas keluar ${formatCurrency(point.cashOut)} · Saldo ${formatCurrency(point.closingBalance)}`}</title>
            {chartBar(point.cashIn, coords[index].x - barWidth - 1, barWidth, y, cashSeries[0].color)}
            {chartBar(point.cashOut, coords[index].x + 1, barWidth, y, cashSeries[1].color)}
            <text x={coords[index].x} y={height - 10} textAnchor="middle" fontSize="11" fill="#57647c">
              {monthLabel(point.period, true)}
            </text>
          </g>
        ))}
        <path d={balanceLine} fill="none" stroke={cashSeries[2].color} strokeWidth="2" strokeLinecap="round" />
        {coords.map((point, index) => point.y !== null && (
          <circle key={point.x} cx={point.x} cy={point.y} r="3.4" fill="white" stroke={cashSeries[2].color} strokeWidth="1.7">
            <title>{`${monthLabel(points[index].period)} · Saldo ${formatCurrency(points[index].closingBalance)}`}</title>
          </circle>
        ))}
      </svg>
    </div>
  )
}

export function CashFlowChart({ data }: { data: CashFlow }) {
  const canPlot = data.points.every((point) => cashSeries.every(({ key }) => canPlotAmount(point[key])))
  const scale = chartScale(canPlot ? data.points : [])
  const hasGaps = data.points.some(point => point.status !== 'AVAILABLE')
  return (
    <DashboardCard
      title="Arus Kas 12 Bulan"
      subtitle="Kas masuk, kas keluar, dan saldo kas"
      className="dashboard-cashflow"
      action={scale.hasValues && (
        <ul className="flex flex-wrap gap-x-3 gap-y-1 text-[10px] font-medium text-slate-700">
          {cashSeries.map(({ key, label, color }) => (
            <li key={key} className="flex items-center gap-1">
              {key === 'closingBalance' ? (
                <span aria-hidden="true" className="relative grid w-4 place-items-center">
                  <span className="absolute h-px w-full bg-[#6150ff]" />
                  <span className="relative size-2 rounded-full border-[1.5px] border-[#6150ff] bg-white" />
                </span>
              ) : (
                <span aria-hidden="true" className="size-2.5 rounded-full" style={{ background: color }} />
              )}
              {label}
            </li>
          ))}
        </ul>
      )}
    >
      {scale.hasValues || !canPlot ? (
        <>
          {canPlot && <CashFlowPlot points={data.points} scale={scale} />}
          {hasGaps && (
            <WidgetNotice inline>{widgetMessage(data, 'Sebagian bulan pada grafik memiliki cakupan data terbatas.')}</WidgetNotice>
          )}
          <div className={canPlot && !data.points.some((point) => point.openingImpact && !/^0(?:\.0+)?$/.test(point.openingImpact)) ? 'sr-only' : 'overflow-x-auto'}>
          <table className="w-full text-xs [&_td]:whitespace-nowrap [&_td]:p-2 [&_td]:text-right [&_th]:p-2">
            <caption>Data Arus Kas 12 Bulan dalam rupiah</caption>
            <thead>
              <tr>
                <th scope="col">Bulan</th>
                <th scope="col">Dampak Saldo Awal</th>
                {cashSeries.map(({ key, label }) => <th key={key} scope="col">{label}</th>)}
              </tr>
            </thead>
            <tbody>
              {data.points.map(point => (
                <tr key={point.period}>
                  <th scope="row">{monthLabel(point.period)}</th>
                  <td>{formatCurrency(point.openingImpact)}</td>
                  {cashSeries.map(({ key }) => (
                    <td key={key}>{point[key] === null ? widgetMessage(point) : formatCurrency(point[key])}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table></div>
        </>
      ) : <WidgetNotice>{widgetMessage(data, 'Belum ada data arus kas.')}</WidgetNotice>}
    </DashboardCard>
  )
}
