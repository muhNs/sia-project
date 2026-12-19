import { useState, type RefObject } from 'react'
import { FileDown, Printer, RotateCcw } from 'lucide-react'
import { downloadCsv } from '@/shared/csv'
import { printReport, reportCsv } from '../reportExport'
import type { ReportDocumentData } from '../reportPresentation'

interface ReportToolbarProps {
  mode: 'period' | 'position'
  compact?: boolean
  from: string
  to?: string
  onFromChange: (value: string) => void
  onToChange?: (value: string) => void
  onApply: () => void
  onReset: () => void
  output: {
    report: ReportDocumentData
    filename: string
    documentRef: RefObject<HTMLElement | null>
  } | null
}

const dateInput = 'mt-1.5 block h-10 w-full rounded-lg border border-[#dce2ef] bg-white px-3 text-xs text-slate-800 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100'
const secondary = 'inline-flex h-10 items-center justify-center gap-2 rounded-lg border border-slate-200 bg-white px-3 text-xs font-semibold text-slate-600 hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-blue-600 disabled:cursor-not-allowed disabled:opacity-40'

export function ReportToolbar({ mode, compact = false, from, to, onFromChange, onToChange, onApply, onReset, output }: ReportToolbarProps) {
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')

  function clearFeedback() {
    setNotice('')
    setError('')
  }

  function exportCsv() {
    if (!output) return
    clearFeedback()
    try {
      downloadCsv(reportCsv(output.report), output.filename)
      setNotice('CSV laporan telah disiapkan.')
    } catch {
      setError('Ekspor CSV gagal. Silakan coba kembali.')
    }
  }

  function print() {
    if (!output) return
    clearFeedback()
    try {
      printReport(output.documentRef.current)
    } catch {
      setError('Dialog cetak tidak dapat dibuka.')
    }
  }

  const pdfButton = (
    <button type="button" disabled={!output} title="Pilih Simpan sebagai PDF di dialog cetak" onClick={print} className={secondary}>
      <Printer size={15} aria-hidden="true" /> Export PDF
    </button>
  )
  const csvButton = (
    <button type="button" disabled={!output} onClick={exportCsv} className={secondary}>
      <FileDown size={15} aria-hidden="true" /> Export CSV
    </button>
  )
  const dateLabel = `min-w-[140px] flex-1 font-semibold text-slate-500 ${compact ? 'text-xs sm:max-w-[190px]' : 'text-[11px]'}`

  return (
    <>
      <form
        noValidate
        onSubmit={event => {
          event.preventDefault()
          clearFeedback()
          onApply()
        }}
        className={`flex flex-wrap items-end gap-3 ${compact ? '' : 'rounded-xl border border-[#e6eaf2] bg-white p-4'}`}
      >
        <label className={dateLabel + (compact ? '' : ' sm:max-w-[190px]')}>
          {mode === 'period' ? 'Tanggal mulai' : 'Posisi per tanggal'}
          <input type="date" required value={from} onChange={event => onFromChange(event.target.value)} className={dateInput} />
        </label>

        {mode === 'period' && (
          <label className={dateLabel}>
            Tanggal akhir
            <input type="date" required value={to} onChange={event => onToChange?.(event.target.value)} className={dateInput} />
          </label>
        )}

        <button type="submit" className="h-10 rounded-lg bg-blue-600 px-4 text-xs font-semibold text-white hover:bg-blue-700 focus-visible:outline-2 focus-visible:outline-blue-600">
          Terapkan
        </button>
        <button type="button" onClick={() => { clearFeedback(); onReset() }} className={secondary}>
          <RotateCcw size={14} aria-hidden="true" /> Reset
        </button>

        <div className="flex flex-wrap gap-2 sm:ml-auto">
          {compact ? <>{pdfButton}{csvButton}</> : <>{csvButton}{pdfButton}</>}
        </div>
      </form>
      {error && <p role="alert" className="rounded-lg border border-red-100 bg-red-50 p-3 text-xs text-red-700">{error}</p>}
      {notice && <p role="status" className="rounded-lg bg-emerald-50 p-3 text-xs text-emerald-700">{notice}</p>}
    </>
  )
}
