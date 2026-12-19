import { Bot, ChevronRight, History } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { PAGE_ROUTES } from '@/constants/navigation'
import { formatCurrency, formatShare, percentageWidth, widgetMessage } from '../dashboardPresentation'
import type { RecentAiActivity, TopAccounts } from '../types/dashboard.types'
import { DashboardCard, WidgetNotice } from './DashboardCard'

export function TopAccountsCard({ data, branchId }: { data: TopAccounts; branchId?: number }) {
  return (
    <DashboardCard title="Top Akun" subtitle="5 akun aset dengan saldo terbesar" className="dashboard-top-accounts">
      {data.items.length ? (
        <>
          <ol className="space-y-2">
            {data.items.map(account => {
              const search = new URLSearchParams({ accountCode: account.accountCode, asOf: data.asOf })
              if (branchId) search.set('branchId', String(branchId))
              return (
                <li key={account.accountCode}>
                  <Link
                    to={{ pathname: PAGE_ROUTES.ledger, search: `?${search}` }}
                    className="flex min-h-10 min-w-0 items-start gap-2 rounded-lg px-0.5 py-1 text-[#1a2142] hover:bg-indigo-50/70 focus-visible:outline-2 focus-visible:outline-indigo-600"
                  >
                    <span className="grid size-6 shrink-0 place-items-center rounded-full bg-[#eef0f7] text-[11px] font-semibold" aria-hidden="true">
                      {account.rank}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="flex flex-wrap items-baseline justify-between gap-x-1.5 gap-y-0.5 text-xs">
                        <span className="min-w-0 wrap-anywhere font-semibold">{account.accountName}</span>
                        <span className="tabular-nums">{formatCurrency(account.amount)}</span>
                      </span>
                      <span className="mt-1 flex items-center gap-2">
                        <span className="h-2 min-w-0 flex-1 overflow-hidden rounded-full bg-[#eceefa]" aria-hidden="true">
                          <span
                            className="block h-full rounded-full bg-[#5948ff]"
                            style={{ width: `${percentageWidth(account.sharePct)}%`, opacity: Math.max(0.38, 1 - (account.rank - 1) * 0.15) }}
                          />
                        </span>
                        <span className="text-[10px] text-slate-600 tabular-nums">{formatShare(account.sharePct)}</span>
                      </span>
                    </span>
                  </Link>
                </li>
              )
            })}
          </ol>
          {data.status === 'PARTIAL_DATA' && <WidgetNotice inline>{widgetMessage(data)}</WidgetNotice>}
        </>
      ) : <WidgetNotice>{widgetMessage(data, 'Belum ada akun aset dengan saldo positif.')}</WidgetNotice>}
    </DashboardCard>
  )
}

export function ActivityCard({ data, timezone }: { data: RecentAiActivity; timezone: string }) {
  const navigate = useNavigate()
  const timestamp = new Intl.DateTimeFormat('id-ID', { timeZone: timezone, dateStyle: 'medium', timeStyle: 'short' })
  const canOpenAgent = data.actionCode === 'OPEN_AI_AGENT'

  function openThread(threadId: string) {
    navigate(PAGE_ROUTES['ai-agent'], { state: { threadId } })
  }

  return (
    <DashboardCard title="Aktivitas AI Terakhir" subtitle="Pembaruan sesi AI Anda" className="dashboard-activity">
      {data.items.length ? (
        <ul className="space-y-2">
          {data.items.map(item => (
            <li key={item.eventId}>
              <button
                type="button"
                disabled={!canOpenAgent}
                onClick={() => openThread(item.threadId)}
                className="flex min-h-11 w-full items-center gap-2.5 rounded-xl bg-[#f4f6fb] px-2.5 py-2 text-left hover:bg-indigo-50 focus-visible:outline-2 focus-visible:outline-indigo-600 disabled:cursor-default"
              >
                <History size={16} className="shrink-0 text-emerald-700" aria-hidden="true" />
                <span className="min-w-0 flex-1">
                  <span className="block wrap-anywhere text-xs leading-snug font-semibold text-[#1b2242]">{item.title}</span>
                  <time dateTime={item.occurredAt} className="mt-0.5 block text-[10px] text-slate-600">
                    {timestamp.format(new Date(item.occurredAt))}
                  </time>
                </span>
                {canOpenAgent && <ChevronRight className="shrink-0 text-slate-500" size={14} aria-hidden="true" />}
              </button>
            </li>
          ))}
        </ul>
      ) : <WidgetNotice>{widgetMessage(data, 'Belum ada pembaruan sesi AI.')}</WidgetNotice>}

      {canOpenAgent && (
        <Link
          to={PAGE_ROUTES['ai-agent']}
          className="mt-3 flex min-h-10 w-full items-center justify-center gap-2 rounded-xl border border-dashed border-[#b9b3ff] bg-[#f6f4ff] px-2 text-xs font-bold text-indigo-700 hover:bg-indigo-100 focus-visible:outline-2 focus-visible:outline-indigo-600"
        >
          <Bot size={16} aria-hidden="true" /> Buka AI Agen
        </Link>
      )}
    </DashboardCard>
  )
}
