import { Navigate, useLocation } from 'react-router-dom'

interface ReportStateProps {
  loading: boolean
  error: string
  requiresLogin: boolean
  retry: () => void
  emptyMessage?: string
}

export function ReportState({ loading, error, requiresLogin, retry, emptyMessage }: ReportStateProps) {
  const location = useLocation()

  if (requiresLogin) {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
  }

  if (loading) {
    return (
      <div className="flex items-center gap-3 rounded-xl border border-[#e6eaf2] bg-white p-4 text-sm text-slate-600">
        <progress className="ai-loading-spinner" aria-label="Memuat laporan" />
        <span>Memuat laporan…</span>
      </div>
    )
  }

  if (error) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-red-100 bg-red-50 p-4 text-sm text-red-700">
        <p role="alert">{error}</p>
        <button
          type="button"
          onClick={retry}
          className="rounded-lg border border-red-200 bg-white px-3 py-2 text-xs font-semibold hover:bg-red-100 focus-visible:outline-2 focus-visible:outline-red-700"
        >
          Coba lagi
        </button>
      </div>
    )
  }

  if (emptyMessage) {
    return (
      <div role="status" className="rounded-xl border border-dashed border-slate-300 bg-white px-5 py-16 text-center">
        <h2 className="font-semibold text-slate-800">{emptyMessage}</h2>
        <p className="mt-2 text-xs text-slate-500">Pilih tanggal lain atau gunakan Reset.</p>
      </div>
    )
  }

  return null
}
