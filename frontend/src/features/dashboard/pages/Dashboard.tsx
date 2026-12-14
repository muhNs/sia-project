import { useState } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { DashboardFilters } from '../components/DashboardFilters'
import { DashboardKpis } from '../components/DashboardKpis'
import { CashFlowChart } from '../components/CashFlowChart'
import { BreakdownCard } from '../components/BreakdownCard'
import { ActivityCard, TopAccountsCard } from '../components/DashboardActivity'
import { RecentTransactionsCard } from '../components/RecentTransactionsCard'
import { dateLabel, isDashboardPeriod } from '../dashboardPresentation'
import { useDashboard, useDashboardFilters } from '../hooks/useDashboard'
import '../dashboard.css'

function LoadError({ error, retry }: { error: string; retry: () => void }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-rose-100 bg-white p-5 text-sm">
      <p role="alert" className="text-rose-800">{error}</p>
      <button type="button" onClick={retry} className="rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-indigo-700 hover:bg-indigo-50 focus-visible:outline-2 focus-visible:outline-indigo-600">
        Coba lagi
      </button>
    </div>
  )
}

export function Dashboard() {
  const location = useLocation()
  const filters = useDashboardFilters()
  const [periodInput, setPeriodInput] = useState<string | null>(null)
  const [period, setPeriod] = useState<string | undefined>()
  const [branchId, setBranchId] = useState('all')
  const [categoryId, setCategoryId] = useState('all')
  const defaultPeriod = filters.data?.defaultPeriod
  const dashboard = useDashboard(period ?? defaultPeriod, filters.data?.branchFilterEnabled ? branchId : 'all', categoryId)
  const data = dashboard.data

  if (filters.requiresLogin || dashboard.requiresLogin) {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
  }

  const periodError = periodInput !== null && (!isDashboardPeriod(periodInput) || (defaultPeriod && periodInput > defaultPeriod))
    ? 'Pilih periode hingga bulan bisnis berjalan atau masukkan bulan dengan format YYYY-MM.'
    : ''

  function changePeriod(value: string) {
    setPeriodInput(value)
    if (isDashboardPeriod(value) && defaultPeriod && value <= defaultPeriod) setPeriod(value)
  }

  return (
    <main className="min-w-0 flex-1 overflow-auto bg-[#f7f8fc] px-3 py-4 sm:px-5 custom-scrollbar">
      <div className="dashboard-content mx-auto w-full max-w-[110rem] space-y-3.5">
        {filters.data && (
          <DashboardFilters
            options={filters.data}
            period={periodInput ?? filters.data.defaultPeriod}
            periodError={periodError}
            branchId={branchId}
            categoryId={categoryId}
            onPeriodChange={changePeriod}
            onBranchChange={setBranchId}
            onCategoryChange={setCategoryId}
          />
        )}

        {(filters.loading || dashboard.loading) && (
          <div className="flex min-h-36 items-center justify-center gap-3 rounded-2xl border border-[#e3e8f3] bg-white p-5 text-sm text-slate-600">
            <progress className="ai-loading-spinner" aria-label="Memuat dashboard" /> Memuat dashboard…
          </div>
        )}
        {filters.error && <LoadError error={filters.error} retry={filters.retry} />}
        {dashboard.error && <LoadError error={dashboard.error} retry={dashboard.retry} />}

        {data && filters.data && (
          <>
            <p className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 px-1 text-xs text-slate-600">
              <span className="font-semibold text-slate-700">{data.entity}</span>
              {data.period.isPartialMonth && <span>Data bulan berjalan hingga {dateLabel(data.period.asOf)}</span>}
            </p>

            <DashboardKpis data={data.kpis} comparisonPeriod={data.period.comparison.dateFrom} />

            <div className="dashboard-insights grid gap-3.5">
              <CashFlowChart data={data.cashFlow} />
              <BreakdownCard type="expense" data={data.expenseComposition} />
              <ActivityCard data={data.recentAiActivity} timezone={data.timezone} />
              <TopAccountsCard data={data.topAccounts} />
              <BreakdownCard type="revenue" data={data.revenueBreakdown} />
            </div>

            <RecentTransactionsCard
              data={data.recentTransactions}
              categories={filters.data.categories}
              matchCount={data.metadata.transactionMatchCount}
            />
          </>
        )}
      </div>
    </main>
  )
}
