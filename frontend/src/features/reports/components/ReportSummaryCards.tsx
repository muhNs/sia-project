import { Landmark, TrendingUp, WalletCards } from 'lucide-react'
import { reportRupiah } from '../reportPresentation'

interface Item {
  label: string
  amountMinor: number | bigint
  detail: string
  accent?: boolean
}

const icons = [WalletCards, Landmark, TrendingUp]

export function ReportSummaryCards({ items }: { items: Item[] }) {
  return (
    <div className="grid min-w-0 grid-cols-1 gap-3 sm:grid-cols-3">
      {items.map(({ label, amountMinor, detail, accent }, index) => {
        const Icon = icons[index] ?? WalletCards
        return (
          <div key={label} className="min-w-0 rounded-xl border border-[#e6eaf2] bg-white p-4 sm:p-5">
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs text-slate-500">{label}</p>
              <span className={`grid size-8 shrink-0 place-items-center rounded-lg ${accent ? 'bg-emerald-50 text-emerald-600' : 'bg-slate-50 text-slate-500'}`}>
                <Icon size={16} aria-hidden="true" />
              </span>
            </div>
            <p className={`mt-3 break-words text-xl font-bold tracking-tight tabular-nums ${accent ? 'text-emerald-700' : 'text-slate-800'}`}>
              {reportRupiah(amountMinor)}
            </p>
            <p className="mt-1.5 text-[10px] text-slate-500">{detail}</p>
          </div>
        )
      })}
    </div>
  )
}
