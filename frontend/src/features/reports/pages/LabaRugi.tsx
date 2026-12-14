import { useRef, useState } from 'react'
import { localDate } from '@/shared/money'
import { ReportDocument } from '../components/ReportDocument'
import { ReportState } from '../components/ReportState'
import { ReportSummaryCards } from '../components/ReportSummaryCards'
import { ReportToolbar } from '../components/ReportToolbar'
import { useProfitLoss } from '../hooks/useReports'
import { profitLossDocument } from '../reportPresentation'

function defaultPeriod() {
  const today = localDate()
  return { from: `${today.slice(0, 7)}-01`, to: today }
}

export function LabaRugi() {
  const [input, setInput] = useState(defaultPeriod)
  const [applied, setApplied] = useState(input)
  const [filterError, setFilterError] = useState('')
  const documentRef = useRef<HTMLElement>(null)
  const { data, ...state } = useProfitLoss(applied.from, applied.to)
  const report = data && data.journalCount > 0 ? profitLossDocument(data) : null
  const output = data && report ? {
    report,
    documentRef,
    filename: `laba-rugi-${data.dateFrom}-${data.dateTo}.csv`,
  } : null

  function apply() {
    if (!input.from || !input.to) {
      setFilterError('Tanggal mulai dan tanggal akhir wajib diisi.')
      return
    }
    if (input.from > input.to) {
      setFilterError('Tanggal mulai tidak boleh melebihi tanggal akhir.')
      return
    }
    setFilterError('')
    setApplied(input)
    state.retry()
  }

  function reset() {
    const period = defaultPeriod()
    setInput(period)
    setApplied(period)
    setFilterError('')
    state.retry()
  }

  return (
    <main className="min-w-0 flex-1 space-y-5 overflow-y-auto bg-[#F8F9FA] p-4 sm:p-6">
      <ReportToolbar
        mode="period"
        from={input.from}
        to={input.to}
        onFromChange={from => setInput(current => ({ ...current, from }))}
        onToChange={to => setInput(current => ({ ...current, to }))}
        onApply={apply}
        onReset={reset}
        output={output}
      />
      {(input.from !== applied.from || input.to !== applied.to) && (
        <p className="text-xs text-slate-500">Perubahan tanggal belum diterapkan.</p>
      )}
      {filterError && <p role="alert" className="rounded-lg border border-red-100 bg-red-50 p-3 text-xs text-red-700">{filterError}</p>}

      {data && (
        <ReportSummaryCards items={[
          { label: 'Total Pendapatan', amountMinor: data.totalRevenueMinor, detail: 'Seluruh pendapatan dalam periode' },
          { label: 'Total Beban', amountMinor: data.totalExpensesMinor, detail: 'Seluruh beban dalam periode' },
          { label: 'Laba / Rugi Bersih', amountMinor: data.profitMinor, detail: 'Pendapatan dikurangi beban', accent: true },
        ]} />
      )}
      <ReportState {...state} emptyMessage={data?.journalCount === 0 ? 'Tidak ada data pada periode ini' : undefined} />
      {report && <ReportDocument report={report} documentRef={documentRef} />}
    </main>
  )
}
