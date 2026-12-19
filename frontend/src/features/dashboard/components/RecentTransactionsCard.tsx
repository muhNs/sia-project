import { useBranchScope } from '@/features/branches/hooks/useBranchScope'
import { useEffect, useId, useState } from 'react'
import { ArrowRight, CheckCircle2, Eye, Tag } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Modal } from '@/components/ui/Modal'
import { PAGE_ROUTES } from '@/constants/navigation'
import { getJournal } from '@/features/journals/api/journal.api'
import { JournalDetailDialog } from '@/features/journals/components/JournalDetailDialog'
import type { Journal } from '@/features/journals/types/journal.types'
import { getApiErrorMessage } from '@/lib/http'
import { dateLabel, formatCurrency, widgetMessage } from '../dashboardPresentation'
import type { CategoryOption, RecentTransaction, RecentTransactions } from '../types/dashboard.types'
import { DashboardCard, WidgetNotice } from './DashboardCard'

const columns = ['Tanggal', 'Ref', 'Deskripsi', 'Kategori', 'Jumlah', 'Status', 'Aksi']
const cashLabels = { IN: 'Kas masuk', OUT: 'Kas keluar', NONE: 'Mutasi kas', UNKNOWN: 'Mutasi kas', TRANSFER: 'Mutasi kas' }
const detailAction = 'rounded-md text-indigo-700 hover:bg-indigo-50 focus-visible:outline-2 focus-visible:outline-indigo-600'

function JournalDetails({ item, onClose }: { item: RecentTransaction; onClose: () => void }) {
  const { branchId } = useBranchScope()
  const [journal, setJournal] = useState<Journal | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    void getJournal(item.journalId, controller.signal, branchId)
      .then(data => { if (!controller.signal.aborted) setJournal(data) })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted) setError(getApiErrorMessage(reason, 'Gagal memuat detail jurnal.'))
      })
    return () => controller.abort()
  }, [item.journalId, branchId])

  if (journal) {
    return <JournalDetailDialog journal={journal} onClose={onClose} canManage={false} onEdit={() => {}} onPost={() => {}} />
  }

  return (
    <Modal open onClose={onClose} title={`Detail Jurnal · ${item.reference}`} maxWidthClass="sm:max-w-lg">
      {error ? <p role="alert" className="text-sm text-rose-700">{error}</p> : (
        <div className="flex items-center gap-2 text-sm text-slate-600">
          <progress className="ai-loading-spinner" aria-label="Memuat detail jurnal" /> Memuat detail jurnal…
        </div>
      )}
    </Modal>
  )
}

function TransactionRow({ item, categoryLabels, onOpen }: {
  item: RecentTransaction
  categoryLabels: Map<string, string>
  onOpen: () => void
}) {
  const netCash = item.amountBasis === 'NET_CASH_MOVEMENT'
  const amountLabel = netCash ? cashLabels[item.cashDirection]
    : item.cashDirection === 'TRANSFER' ? 'Total debit · Transfer internal' : 'Total debit'
  const amountColor = netCash && item.cashDirection === 'IN' ? 'text-emerald-800'
    : netCash && item.cashDirection === 'OUT' ? 'text-rose-800' : 'text-[#1b2242]'

  return (
    <tr className="text-xs text-slate-700 hover:bg-[#fafbff]">
      <td className="whitespace-nowrap px-3 py-2.5">
        <time dateTime={item.transactionDate}>{dateLabel(item.transactionDate)}</time>
      </td>
      <th scope="row" className="dashboard-transaction-ref px-2 py-1 text-left font-semibold">
        <button type="button" className={`min-h-9 px-1 text-left ${detailAction}`} onClick={onOpen}>{item.reference}</button>
      </th>
      <td className="min-w-[9rem] px-3 py-2.5">{item.description}</td>
      <td className="px-3 py-2.5">
        {item.categories.length ? (
          <span className="flex items-start gap-1.5">
            <Tag className="mt-0.5 shrink-0 text-slate-500" size={13} aria-hidden="true" />
            <span className="wrap-anywhere">{item.categories.map(id => categoryLabels.get(id) ?? id).join(', ')}</span>
          </span>
        ) : '—'}
      </td>
      <td className="whitespace-nowrap px-3 py-2.5 text-right">
        <span className={`font-semibold tabular-nums ${amountColor}`}>{formatCurrency(item.amount)}</span>
        <span className="mt-0.5 block text-[10px] text-slate-600">{amountLabel}</span>
      </td>
      <td className="px-3 py-2.5">
        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-1 text-[10px] font-semibold text-emerald-800">
          <CheckCircle2 size={11} aria-hidden="true" /> Diposting
        </span>
      </td>
      <td className="px-3 py-1 text-center">
        <button type="button" onClick={onOpen} aria-label={`Lihat detail ${item.reference}`} className={`inline-grid size-9 place-items-center ${detailAction}`}>
          <Eye size={15} aria-hidden="true" />
        </button>
      </td>
    </tr>
  )
}

export function RecentTransactionsCard({ data, categories, matchCount }: {
  data: RecentTransactions
  categories: CategoryOption[]
  matchCount: number
}) {
  const captionId = useId()
  const [selected, setSelected] = useState<RecentTransaction | null>(null)
  const categoryLabels = new Map(categories.map(category => [category.id, category.label]))

  return (
    <DashboardCard
      title="Transaksi Terbaru"
      subtitle={matchCount > data.items.length ? `Menampilkan ${data.items.length} dari ${matchCount} transaksi` : undefined}
      action={(
        <Link to={PAGE_ROUTES.journals} className="flex min-h-7 items-center gap-1.5 rounded-md text-xs font-semibold text-indigo-700 hover:underline focus-visible:outline-2 focus-visible:outline-indigo-600">
          Lihat Semua <ArrowRight size={14} aria-hidden="true" />
        </Link>
      )}
    >
      {data.items.length ? (
        <>
          <div
            role="region"
            aria-labelledby={captionId}
            tabIndex={0}
            className="dashboard-transactions-scroll overflow-auto rounded-xl focus-visible:outline-2 focus-visible:outline-indigo-600"
          >
            <table className="w-full min-w-[665px] border-separate border-spacing-0 text-left">
              <caption id={captionId} className="sr-only">Daftar transaksi terbaru dari jurnal terposting</caption>
              <thead className="sticky top-0 z-10 bg-[#f1f3fa] text-[10px] tracking-wide text-slate-700 uppercase">
                <tr>
                  {columns.map(label => (
                    <th
                      key={label}
                      scope="col"
                      className={`px-3 py-2 font-semibold ${label === 'Jumlah' ? 'text-right' : ''} ${label === 'Aksi' ? 'text-center' : ''}`}
                    >
                      {label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="dashboard-transaction-rows">
                {data.items.map(item => (
                  <TransactionRow key={item.journalId} item={item} categoryLabels={categoryLabels} onOpen={() => setSelected(item)} />
                ))}
              </tbody>
            </table>
          </div>
          {data.status === 'PARTIAL_DATA' && <WidgetNotice inline>{widgetMessage(data)}</WidgetNotice>}
        </>
      ) : <WidgetNotice>{widgetMessage(data, 'Belum ada transaksi terposting.')}</WidgetNotice>}

      {selected && <JournalDetails key={selected.journalId} item={selected} onClose={() => setSelected(null)} />}
    </DashboardCard>
  )
}
