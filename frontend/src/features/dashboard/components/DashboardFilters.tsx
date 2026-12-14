import { Building2, CalendarDays, ChevronDown, Tag } from 'lucide-react'
import { useId, type ReactNode } from 'react'
import type { CategoryScope, DashboardFiltersResponse } from '../types/dashboard.types'

const categoryScopeLabels: Record<CategoryScope, string> = {
  expenseComposition: 'Komposisi Beban',
  revenueBreakdown: 'Pendapatan per Kategori',
  recentTransactions: 'Transaksi Terbaru',
}

const fieldClass = 'h-9 min-w-0 w-full rounded-lg border border-[#d7deed] bg-white pr-8 pl-9 text-xs font-medium text-slate-800 focus-visible:outline-2 focus-visible:outline-indigo-600 disabled:cursor-not-allowed disabled:bg-[#f5f6fb] disabled:text-slate-500'

function FilterField({ label, icon, children }: { label: string; icon: ReactNode; children: ReactNode }) {
  return (
    <label className="grid min-w-0 grid-cols-[4rem_minmax(0,1fr)] items-center gap-2 text-xs font-semibold text-[#181d36]">
      <span>{label}</span>
      <span className="relative min-w-0">
        <span className="pointer-events-none absolute inset-y-0 left-3 flex items-center text-slate-500" aria-hidden="true">
          {icon}
        </span>
        {children}
      </span>
    </label>
  )
}

interface DashboardFiltersProps {
  options: DashboardFiltersResponse
  period: string
  periodError: string
  branchId: string
  categoryId: string
  onPeriodChange: (period: string) => void
  onBranchChange: (id: string) => void
  onCategoryChange: (id: string) => void
}

export function DashboardFilters({
  options, period, periodError, branchId, categoryId, onPeriodChange, onBranchChange, onCategoryChange,
}: DashboardFiltersProps) {
  const branchHintId = useId()
  const periodHintId = useId()
  const categoryHintId = useId()
  const category = options.categories.find(item => item.id === categoryId)
  const categoryHint = category && category.id !== 'all' && category.appliesTo.length
    ? category.appliesTo.map(scope => categoryScopeLabels[scope]).join(', ')
    : ''

  return (
    <section aria-label="Filter dashboard" className="rounded-2xl border border-[#e5e9f4] bg-[#edf0f8] px-4 py-3">
      <div className="grid max-w-5xl gap-x-6 gap-y-2.5 sm:grid-cols-2 lg:grid-cols-3">
        <FilterField label="Periode" icon={<CalendarDays size={16} />}>
          <input
            type="month"
            lang="id-ID"
            className={fieldClass}
            value={period}
            max={options.defaultPeriod}
            name="period"
            required
            pattern="[0-9]{4}-(0[1-9]|1[0-2])"
            placeholder="YYYY-MM"
            aria-invalid={Boolean(periodError)}
            aria-describedby={periodError ? periodHintId : undefined}
            onChange={event => onPeriodChange(event.target.value)}
          />
        </FilterField>

        <FilterField label="Cabang" icon={<Building2 size={16} />}>
          <select
            className={`appearance-none ${fieldClass}`}
            value={branchId}
            disabled={!options.branchFilterEnabled}
            aria-describedby={options.branchFilterEnabled ? undefined : branchHintId}
            onChange={event => onBranchChange(event.target.value)}
          >
            {options.branches.map(branch => <option value={branch.id} key={branch.id}>{branch.label}</option>)}
          </select>
          <ChevronDown className="pointer-events-none absolute top-2.5 right-2 text-slate-500" size={15} aria-hidden="true" />
        </FilterField>

        <FilterField label="Kategori" icon={<Tag size={16} />}>
          <select
            className={`appearance-none ${fieldClass}`}
            value={categoryId}
            aria-describedby={categoryHint ? categoryHintId : undefined}
            onChange={event => onCategoryChange(event.target.value)}
          >
            {options.categories.map(item => <option value={item.id} key={item.id}>{item.label}</option>)}
          </select>
          <ChevronDown className="pointer-events-none absolute top-2.5 right-2 text-slate-500" size={15} aria-hidden="true" />
        </FilterField>
      </div>

      {!options.branchFilterEnabled && <p id={branchHintId} className="sr-only">Dashboard mencakup satu pembukuan.</p>}
      {periodError && <p id={periodHintId} role="alert" className="mt-2 text-xs text-rose-800">{periodError}</p>}
      {categoryHint && <p id={categoryHintId} className="mt-2 text-xs text-slate-700">Kategori berlaku pada {categoryHint}.</p>}
    </section>
  )
}
