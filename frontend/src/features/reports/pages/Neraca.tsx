import { MappingNotice } from '../components/MappingNotice'
import { useRef, useState } from 'react'
import { AlertTriangle, CheckCircle2 } from 'lucide-react'
import { localDate } from '@/shared/money'
import { ReportDocument } from '../components/ReportDocument'
import { ReportState } from '../components/ReportState'
import { ReportSummaryCards } from '../components/ReportSummaryCards'
import { ReportToolbar } from '../components/ReportToolbar'
import { useBalanceSheet } from '../hooks/useReports'
import { balanceSheetDocument, reportRupiah } from '../reportPresentation'

export function Neraca() {
  const [input, setInput] = useState(() => localDate())
  const [applied, setApplied] = useState(input)
  const [filterError, setFilterError] = useState('')
  const documentRef = useRef<HTMLElement>(null)
  const { data, ...state } = useBalanceSheet(applied)
  const report = data && data.journalCount > 0 ? balanceSheetDocument(data) : null
  const output = data && report ? {
    report,
    documentRef,
    filename: `neraca-${data.branch ? data.branch.code + '-' : ''}${data.asOf}.csv`,
  } : null

  function apply() {
    if (!input) {
      setFilterError('Tanggal posisi wajib diisi.')
      return
    }
    setFilterError('')
    setApplied(input)
    state.retry()
  }

  function reset() {
    const today = localDate()
    setInput(today)
    setApplied(today)
    setFilterError('')
    state.retry()
  }

  return (
    <main className="min-w-0 flex-1 space-y-5 overflow-y-auto bg-[#F8F9FA] p-4 sm:p-6">
      <ReportToolbar mode="position" from={input} onFromChange={setInput} onApply={apply} onReset={reset} output={output} />
      {input !== applied && <p className="text-xs text-slate-500">Perubahan tanggal belum diterapkan.</p>}
      {filterError && <p role="alert" className="rounded-lg border border-red-100 bg-red-50 p-3 text-xs text-red-700">{filterError}</p>}

      {data?.mappingIncomplete && <MappingNotice count={data.unmappedAccountCount} />}
      {!!data?.journalCount && (
        <ReportSummaryCards items={[
          { label: 'Total Aset', amountMinor: data.totalAssetsMinor, detail: 'Sumber daya yang dimiliki perusahaan' },
          { label: 'Total Liabilitas', amountMinor: data.totalLiabilitiesMinor, detail: 'Kewajiban perusahaan kepada pihak lain' },
          { label: 'Total Ekuitas', amountMinor: data.totalEquityMinor, detail: 'Ekuitas tercatat dan laba yang belum ditutup', accent: true },
        ]} />
      )}
      <ReportState {...state} emptyMessage={data?.journalCount === 0 ? 'Belum ada data pada tanggal ini' : undefined} />
      {data && report && (
        <>
          <div className={`flex flex-wrap items-center justify-between gap-3 rounded-xl border p-4 text-xs ${data.isBalanced ? 'border-emerald-100 bg-emerald-50 text-emerald-700' : 'border-amber-100 bg-amber-50 text-amber-800'}`}>
            <span className="flex items-center gap-2">
              {data.isBalanced ? <CheckCircle2 size={17} aria-hidden="true" /> : <AlertTriangle size={17} aria-hidden="true" />}
              <strong>{report.balanceStatus}</strong> · Aset = Liabilitas + Ekuitas
            </span>
            <span className="font-semibold tabular-nums">Selisih: {reportRupiah(data.differenceMinor)}</span>
          </div>
          <ReportDocument report={report} documentRef={documentRef} />
        </>
      )}
    </main>
  )
}
