import { useCallback, useState } from 'react'
import { Link, Navigate, useLocation } from 'react-router-dom'
import { useAuth } from '@/features/auth/authContext'
import { useBranchScope } from '@/features/branches/hooks/useBranchScope'
import { UserStatusBadge } from '@/features/users/components/UserStatusBadge'
import { useApiRead } from '@/shared/api/useApiRead'
import { localDate } from '@/shared/money'
import { getBranchesDashboard } from '../api/dashboard.api'
import { MappingNotice } from '@/features/reports/components/MappingNotice'
import { DashboardFilters } from '../components/DashboardFilters'
import { DashboardKpis } from '../components/DashboardKpis'
import { CashFlowChart } from '../components/CashFlowChart'
import { BreakdownCard } from '../components/BreakdownCard'
import { ActivityCard, TopAccountsCard } from '../components/DashboardActivity'
import { RecentTransactionsCard } from '../components/RecentTransactionsCard'
import { dateLabel, formatCurrency, isDashboardPeriod, widgetMessage } from '../dashboardPresentation'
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
  const { user } = useAuth()
  const { branchId } = useBranchScope()
  const [period, setPeriod] = useState<string>()
  return user?.role === 'ADMIN' && !branchId
    ? <BranchesDashboard period={period ?? localDate().slice(0, 7)} onPeriodChange={setPeriod} />
    : <BranchDashboard key={branchId ?? 'own'} branchId={branchId} period={period} onPeriodChange={setPeriod} />
}

function BranchDashboard({ branchId, period, onPeriodChange }: { branchId?: number; period?: string; onPeriodChange: (period: string) => void }) {
  const { user } = useAuth()
  const location = useLocation()
  const filters = useDashboardFilters(branchId)
  const [periodInput, setPeriodInput] = useState<string | null>(null)
  const [categoryId, setCategoryId] = useState('all')
  const defaultPeriod = filters.data?.defaultPeriod
  const dashboard = useDashboard(filters.data ? (period ?? defaultPeriod) : undefined, branchId, categoryId)
  const data = dashboard.data

  if (filters.requiresLogin || dashboard.requiresLogin) {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
  }

  const periodError = periodInput !== null && (!isDashboardPeriod(periodInput) || (defaultPeriod && periodInput > defaultPeriod))
    ? 'Pilih periode hingga bulan bisnis berjalan atau masukkan bulan dengan format YYYY-MM.'
    : ''

  function changePeriod(value: string) {
    setPeriodInput(value)
    if (isDashboardPeriod(value) && defaultPeriod && value <= defaultPeriod) onPeriodChange(value)
  }

  return (
    <main className="min-w-0 flex-1 overflow-auto bg-[#f7f8fc] px-3 py-4 sm:px-5 custom-scrollbar">
      <div className="dashboard-content mx-auto w-full max-w-[110rem] space-y-3.5">
        {filters.data && (
          <DashboardFilters
            options={filters.data}
            period={periodInput ?? period ?? filters.data.defaultPeriod}
            periodError={periodError}
            categoryId={categoryId}
            onPeriodChange={changePeriod}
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
              <span className="font-semibold text-slate-700">{data.branch?.name ?? data.entity}</span>
              {data.period.isPartialMonth && <span>Data bulan berjalan hingga {dateLabel(data.period.asOf)}</span>}
            </p>

            {data.metadata.coverageStart && <p className="text-xs text-slate-600">Cakupan data sejak {dateLabel(data.metadata.coverageStart)}</p>}
            {data.metadata.mappingIncomplete && <MappingNotice count={data.metadata.unmappedAccountCounts.revenue + data.metadata.unmappedAccountCounts.expenses} />}
            {data.cashFlow.reasonCode === 'CASH_MAPPING_REQUIRED' && <p role="status" className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
              Konfigurasi akun kas belum lengkap. <Link to={branchId ? '/branches?branchId=' + branchId : '/branches'} className="underline">{user?.role === 'ADMIN' ? 'Lihat konfigurasi cabang' : 'Buka Cabang Saya'}</Link>
            </p>}
            <DashboardKpis data={data.kpis} comparisonPeriod={data.period.comparison.dateFrom} />

            <div className="dashboard-insights grid gap-3.5">
              <CashFlowChart data={data.cashFlow} />
              <BreakdownCard type="expense" data={data.expenseComposition} />
              {user?.role === 'ACCOUNTANT' && data.recentAiActivity.status !== 'NOT_SUPPORTED' && <ActivityCard data={data.recentAiActivity} timezone={data.timezone} />}
              <TopAccountsCard data={data.topAccounts} branchId={branchId} />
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

function BranchesDashboard({ period, onPeriodChange }: { period: string; onPeriodChange: (period: string) => void }) {
  const { selectBranch } = useBranchScope()
  const max = localDate().slice(0, 7)
  const load = useCallback((signal: AbortSignal) => getBranchesDashboard(period, signal), [period])
  const { data, loading, error, reload } = useApiRead(load)
  return <main className="min-w-0 flex-1 space-y-4 overflow-auto bg-[#f7f8fc] p-4 sm:p-6">
    <label className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-[#edf0f8] px-4 py-3 text-sm font-semibold">
      Periode <input type="month" max={max} value={period} onChange={(event) => {
        if (isDashboardPeriod(event.target.value) && event.target.value <= max) onPeriodChange(event.target.value)
      }} className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 font-normal" />
    </label>
    {loading && <p role="status" className="p-5 text-sm text-slate-600">Memuat ringkasan cabang…</p>}
    {error && <LoadError error={error} retry={reload} />}
    {data && (data.items.length ? <>
      <p className="text-sm text-slate-600">Periode {dateLabel(data.period.dateFrom)} – {dateLabel(data.period.dateTo)}. Tanda — menunjukkan nilai yang belum tersedia.</p>
      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
        <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
          <caption className="sr-only">Ringkasan Dashboard per cabang</caption>
          <thead className="bg-slate-50 text-xs uppercase text-slate-600"><tr>
            {['Cabang', 'Status', 'Cakupan', 'Jurnal', 'Pendapatan', 'Beban', 'Laba Bersih', 'Aksi'].map((label, index) =>
              <th scope="col" key={label} className={'whitespace-nowrap px-4 py-3 ' + (index > 2 && index < 7 ? 'text-right' : '')}>{label}</th>)}
          </tr></thead>
          <tbody className="divide-y divide-slate-100">{data.items.map((item) => <tr key={item.branch.id}>
            <th scope="row" className="whitespace-nowrap px-4 py-3">{item.branch.code} · {item.branch.name}</th>
            <td className="px-4 py-3"><UserStatusBadge status={item.active ? 'ACTIVE' : 'INACTIVE'} /></td>
            <td className="min-w-36 px-4 py-3">{item.coverage.status === 'AVAILABLE' ? 'Tersedia' : widgetMessage(item.coverage)}</td>
            <td className="px-4 py-3 text-right tabular-nums">{item.journalCount}</td>
            {[item.revenue, item.expenses, item.netProfit].map((value, index) => <td key={index}
              className="whitespace-nowrap px-4 py-3 text-right tabular-nums">{formatCurrency(value)}</td>)}
            <td className="whitespace-nowrap px-4 py-3"><button type="button" onClick={() => selectBranch(item.branch.id)}
              className="font-semibold text-indigo-700 hover:underline">Lihat Dashboard</button></td>
          </tr>)}</tbody>
        </table>
      </div>
    </> : <section className="space-y-3 rounded-xl border border-dashed border-slate-300 bg-white p-6">
      <h2 className="font-semibold text-slate-900">Belum ada cabang</h2>
      <Link className="inline-block rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white" to="/branches?new=1">Tambah Cabang</Link>
    </section>)}
  </main>
}
