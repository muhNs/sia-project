import { MessageSquare, Plus, X } from 'lucide-react';
import { useEffect, useMemo, useRef, type ReactNode } from 'react';
import type { AgentThreadSummary } from '../types/aiAssistant.types';

interface ChatHistoryPanelProps {
  items: AgentThreadSummary[];
  total: number;
  loadingMore: boolean;
  busy: boolean;
  onLoadMore: () => void;
  activeThreadId?: string;
  dialogOpen: boolean;
  onCloseDialog: () => void;
  onNewThread: () => void;
  onSelectThread: (threadId: string) => void;
}

const BUSINESS_TIME_ZONE = 'Asia/Jakarta';
const historyTimestamp = new Intl.DateTimeFormat('id-ID', { timeZone: BUSINESS_TIME_ZONE, day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
const statusLabels: Record<AgentThreadSummary['status'], string> = {
  EMPTY: 'Baru', PROCESSING: 'Diproses', NEEDS_CLARIFICATION: 'Perlu klarifikasi',
  READY_FOR_REVIEW: 'Siap ditinjau', EDITING: 'Diedit', NEEDS_CORRECTION: 'Perlu koreksi',
  SAVING: 'Menyimpan', DRAFT_SAVED: 'Draft tersimpan', CANCELLED: 'Dibatalkan', FAILED: 'Gagal',
};
const dayFormatter = new Intl.DateTimeFormat('en-CA', {
  timeZone: BUSINESS_TIME_ZONE,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
});

function dateKey(value: Date) {
  return dayFormatter.format(value);
}

function groupHistory(items: AgentThreadSummary[]) {
  const now = new Date();
  const today = dateKey(now);
  const yesterdayDate = new Date(now);
  yesterdayDate.setDate(now.getDate() - 1);
  const yesterday = dateKey(yesterdayDate);
  const sevenDaysAgo = new Date(now);
  sevenDaysAgo.setDate(now.getDate() - 7);

  return [
    { label: 'Hari ini', items: items.filter((item) => dateKey(new Date(item.updatedAt)) === today) },
    { label: 'Kemarin', items: items.filter((item) => dateKey(new Date(item.updatedAt)) === yesterday) },
    {
      label: '7 hari terakhir',
      items: items.filter((item) => {
        const updated = new Date(item.updatedAt);
        const key = dateKey(updated);
        return key !== today && key !== yesterday && updated >= sevenDaysAgo;
      }),
    },
    { label: 'Lebih lama', items: items.filter((item) => new Date(item.updatedAt) < sevenDaysAgo && dateKey(new Date(item.updatedAt)) !== today && dateKey(new Date(item.updatedAt)) !== yesterday) },
  ].filter((group) => group.items.length > 0);
}

interface HistoryContentProps extends Omit<ChatHistoryPanelProps, 'dialogOpen' | 'onCloseDialog'> {
  idPrefix: string;
}

function HistoryContent({
  items,
  total,
  loadingMore,
  busy,
  onLoadMore,
  activeThreadId,
  onNewThread,
  onSelectThread,
  idPrefix,
}: HistoryContentProps) {
  const groups = useMemo(() => groupHistory(items), [items]);

  return (
    <>
      <div className="flex items-center justify-between gap-2 border-b border-slate-200 px-3 py-4">
        <h2 className="flex items-center gap-2 text-sm font-bold text-[#141A35]">
          <MessageSquare size={18} aria-hidden="true" /> Riwayat Chat
        </h2>
        <span className="text-xs text-[#52617A]">{total} sesi</span>
      </div>
      {idPrefix === 'dialog' && <div className="p-3">
        <button type="button" disabled={busy} onClick={onNewThread} className="inline-flex min-h-11 w-full items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-3 text-sm font-bold text-[#141A35] shadow-sm hover:bg-slate-50 disabled:opacity-60">
          <Plus size={18} aria-hidden="true" /> Chat Baru
        </button>
      </div>}
      <div className="custom-scrollbar min-h-0 flex-1 space-y-4 overflow-y-auto px-3 py-3">
        {groups.length ? groups.map((group) => (
          <section key={group.label} aria-labelledby={`${idPrefix}-history-${group.label.replace(/\s/g, '-').toLowerCase()}`}>
            <h3 id={`${idPrefix}-history-${group.label.replace(/\s/g, '-').toLowerCase()}`} className="mb-2 text-[11px] font-bold uppercase tracking-wide text-[#52617A]">{group.label}</h3>
            <ul className="grid min-w-0 grid-cols-[minmax(0,1fr)] gap-2">
              {group.items.map((item) => {
                const active = item.threadId === activeThreadId;
                return (
                  <li key={item.threadId} className="min-w-0">
                    <button
                      type="button"
                      aria-current={active ? 'page' : undefined}
                      title={item.title}
                      onClick={() => onSelectThread(item.threadId)}
                      className={`min-h-14 w-full min-w-0 rounded-xl border px-2.5 py-2 text-left transition ${active ? 'border-indigo-300 bg-indigo-50 text-indigo-800' : 'border-slate-200 bg-white text-slate-700 hover:border-indigo-200'}`}
                    >
                      <span className="block truncate text-xs font-bold">{item.title}</span>
                      <span className="mt-1 block text-[11px] text-slate-600">{statusLabels[item.status]}</span>
                      <time dateTime={item.updatedAt} className="block text-[11px] text-slate-500">{historyTimestamp.format(new Date(item.updatedAt))}</time>
                    </button>
                  </li>
                );
              })}
            </ul>
          </section>
        )) : (
          <p className="rounded-xl border border-dashed border-slate-300 px-3 py-5 text-center text-xs leading-5 text-slate-500">Belum ada sesi. Kirim transaksi untuk membuat riwayat pertama.</p>
        )}
      </div>
      {items.length < total && <button type="button" disabled={busy || loadingMore} onClick={onLoadMore} className="mx-3 mb-3 min-h-10 rounded-lg border border-slate-300 bg-white px-3 text-xs font-bold text-slate-700 disabled:opacity-60">{loadingMore ? 'Memuat…' : 'Muat sesi lainnya'}</button>}
    </>
  );
}

export function ChatHistoryPanel(props: ChatHistoryPanelProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (props.dialogOpen && !dialog.open) dialog.showModal();
    if (!props.dialogOpen && dialog.open) dialog.close();
  }, [props.dialogOpen]);

  function selectAndClose(threadId: string) {
    props.onSelectThread(threadId);
    props.onCloseDialog();
  }

  function newAndClose() {
    props.onNewThread();
    props.onCloseDialog();
  }

  const contentProps = {
    items: props.items,
    total: props.total,
    loadingMore: props.loadingMore,
    busy: props.busy,
    onLoadMore: props.onLoadMore,
    activeThreadId: props.activeThreadId,
    onNewThread: props.onNewThread,
    onSelectThread: props.onSelectThread,
    idPrefix: 'desktop',
  };
  let dialogContent: ReactNode = null;
  if (props.dialogOpen) {
    dialogContent = (
      <div className="flex h-full min-h-0 flex-col bg-[#F8F9FA]">
        <button type="button" autoFocus onClick={props.onCloseDialog} className="absolute right-2 top-2 z-10 grid size-11 place-items-center rounded-full bg-white text-slate-600 shadow-sm hover:bg-slate-100" aria-label="Tutup riwayat chat"><X size={19} /></button>
        <HistoryContent {...contentProps} onNewThread={newAndClose} onSelectThread={selectAndClose} idPrefix="dialog" />
      </div>
    );
  }

  return (
    <>
      <aside className="ai-history-desktop sticky top-0 h-[calc(100dvh-7.75rem)] min-h-0 min-w-0 flex-col overflow-hidden rounded-2xl border border-slate-200 bg-[#F8F9FA]" aria-label="Riwayat Chat">
        <HistoryContent {...contentProps} />
      </aside>
      <dialog
        id="ai-history-dialog"
        ref={dialogRef}
        onCancel={(event) => { event.preventDefault(); props.onCloseDialog(); }}
        onClose={props.onCloseDialog}
        onClick={(event) => { if (event.target === event.currentTarget) props.onCloseDialog(); }}
        className="fixed inset-y-0 right-0 ml-auto h-dvh w-[min(23rem,calc(100%-2rem))] max-w-none overflow-hidden border-0 bg-transparent p-0 shadow-2xl backdrop:bg-slate-950/35"
        aria-label="Riwayat Chat"
      >
        {dialogContent}
      </dialog>
    </>
  );
}
