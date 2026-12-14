import { AlertTriangle, CheckCircle2, Edit3, ExternalLink, Info, Save } from 'lucide-react';
import { useState } from 'react';
import type {
  AccountOption,
  DraftJournalInput,
  JournalTransactionValidation,
} from '@/features/journals/types/journal.types';
import type {
  AgentThreadSnapshot,
  AgentThreadStatus,
  AgentTransaction,
} from '../types/aiAssistant.types';
import { ProposalEditor } from './ProposalEditor';

interface JournalProposalPanelProps {
  snapshot: AgentThreadSnapshot | null;
  status: AgentThreadStatus;
  accounts: AccountOption[];
  editingTransactionId: string | null;
  editDraft: DraftJournalInput | null;
  editValidation: JournalTransactionValidation | null;
  editSaving: boolean;
  onStartEdit: (transaction: AgentTransaction) => void;
  onEditDraftChange: (transaction: DraftJournalInput) => void;
  onCancelEdit: () => void;
  onSaveEdit: () => void;
  onAnswerInConversation: () => void;
  onApprove: () => void;
  onOpenJournals: () => void;
}

const money = new Intl.NumberFormat('id-ID', {
  style: 'currency',
  currency: 'IDR',
  minimumFractionDigits: 0,
  maximumFractionDigits: 2,
});

function formatMoney(value: string | null) {
  if (value === null) return '—';
  return money.format(Number(value) || 0).replace(/\s/g, '');
}

function amountFromDescription(description: string) {
  const match = description.match(/rp\s*([\d.]+(?:,\d{1,2})?)/i);
  if (!match) return '0.00';
  const normalized = /,\d{1,2}$/.test(match[1])
    ? match[1].replace(/\./g, '').replace(',', '.')
    : match[1].replace(/[.,]/g, '');
  return String(Number(normalized) || 0);
}

function statusBadge(transaction: AgentTransaction) {
  if (transaction.status === 'READY_FOR_REVIEW') {
    return <span className="rounded-md bg-emerald-50 px-2 py-1 text-xs font-bold text-emerald-700">Siap ditinjau</span>;
  }
  if (transaction.status === 'NEEDS_CLARIFICATION') {
    return <span className="rounded-md bg-amber-50 px-2 py-1 text-xs font-bold text-amber-800">Perlu klarifikasi</span>;
  }
  if (transaction.status === 'DRAFT_SAVED') {
    return <span className="rounded-md bg-violet-50 px-2 py-1 text-xs font-bold text-violet-700">Draf tersimpan</span>;
  }
  return <span className="rounded-md bg-rose-50 px-2 py-1 text-xs font-bold text-rose-700">Perlu koreksi</span>;
}

export function JournalProposalPanel({
  snapshot,
  status,
  accounts,
  editingTransactionId,
  editDraft,
  editValidation,
  editSaving,
  onStartEdit,
  onEditDraftChange,
  onCancelEdit,
  onSaveEdit,
  onAnswerInConversation,
  onApprove,
  onOpenJournals,
}: JournalProposalPanelProps) {
  const [openTransactions, setOpenTransactions] = useState<Record<string, boolean>>({});

  if (status === 'PROCESSING' && !snapshot) {
    return (
      <section className="grid min-h-[32rem] min-w-0 place-items-center rounded-2xl border border-slate-200 bg-white p-6 text-center shadow-sm" aria-label="Usulan jurnal">
        <div>
          <progress className="ai-loading-spinner mx-auto" aria-label="Menyiapkan usulan jurnal" />
          <h2 className="mt-4 font-bold text-[#141A35]">Menyiapkan usulan jurnal</h2>
          <p className="mt-2 text-sm text-[#52617A]">Mencocokkan akun CoA dan memvalidasi debit serta kredit.</p>
        </div>
      </section>
    );
  }

  if (!snapshot) {
    return (
      <section className="grid min-h-[32rem] min-w-0 place-items-center rounded-2xl border border-dashed border-slate-300 bg-white p-6 text-center" aria-label="Usulan jurnal">
        <div className="max-w-sm">
          <span className="mx-auto grid size-12 place-items-center rounded-2xl bg-indigo-50 text-indigo-600" aria-hidden="true"><Info size={22} /></span>
          <h2 className="mt-4 text-base font-bold text-slate-900">Usulan jurnal akan muncul di sini</h2>
          <p className="mt-2 text-sm leading-6 text-slate-500">Kirim deskripsi transaksi untuk mulai.</p>
        </div>
      </section>
    );
  }

  const readyCount = snapshot.transactions.filter((item) => item.status === 'READY_FOR_REVIEW').length;
  const clarificationCount = snapshot.transactions.filter((item) => item.status === 'NEEDS_CLARIFICATION').length;
  const correctionCount = snapshot.transactions.filter((item) => item.status === 'NEEDS_CORRECTION').length;
  const saved = snapshot.status === 'DRAFT_SAVED';
  const readOnly = saved || snapshot.status === 'CANCELLED' || Boolean(snapshot.canRetry)
    || status === 'PROCESSING' || status === 'SAVING' || status === 'EDITING';
  const defaultOpenId = snapshot.transactions.find((item) => item.status === 'READY_FOR_REVIEW')?.transactionId
    ?? snapshot.transactions[0]?.transactionId;
  const actionLocked = !snapshot.canApprove || Boolean(editingTransactionId) || readOnly;
  const reason = clarificationCount
    ? `${clarificationCount} transaksi masih perlu dijawab.`
    : correctionCount
      ? `${correctionCount} transaksi masih perlu dikoreksi.`
      : editingTransactionId
        ? 'Simpan atau batalkan perubahan jurnal terlebih dahulu.'
        : '';

  return (
    <section id="ai-proposals" className="flex min-h-[32rem] min-w-0 flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm" aria-labelledby="proposal-panel-heading">
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-3 py-4 sm:px-4">
        <h2 id="proposal-panel-heading" className="text-base font-bold text-[#141A35]">Usulan jurnal</h2>
        <p className="text-xs font-semibold">
          <span className="text-emerald-700">{readyCount} siap ditinjau</span>
          {clarificationCount > 0 && <span className="text-amber-800"> · {clarificationCount} perlu klarifikasi</span>}
          {correctionCount > 0 && <span className="text-rose-700"> · {correctionCount} perlu koreksi</span>}
          {saved && <span className="text-violet-700"> · {snapshot.savedJournals.length} draf tersimpan</span>}
        </p>
      </header>

      <div className="min-w-0 flex-1 space-y-2.5 p-2.5 sm:p-3">
        {snapshot.transactions.map((transaction) => {
          const storedOpen = openTransactions[transaction.transactionId];
          const isOpen = editingTransactionId === transaction.transactionId
            || (storedOpen ?? transaction.transactionId === defaultOpenId);
          const amount = Number(transaction.totalDebit) > 0
            ? transaction.totalDebit
            : amountFromDescription(transaction.description);
          const balanced = transaction.status === 'READY_FOR_REVIEW'
            && transaction.validationErrors.length === 0
            && Number(transaction.totalDebit) === Number(transaction.totalCredit);
          const editing = editingTransactionId === transaction.transactionId;

          return (
            <details
              key={transaction.transactionId}
              open={isOpen}
              onToggle={(event) => {
                const open = event.currentTarget.open;
                if (!editing || open) {
                  setOpenTransactions((current) => ({ ...current, [transaction.transactionId]: open }));
                }
              }}
              className="min-w-0 overflow-hidden rounded-xl border border-slate-200 bg-white open:border-indigo-200"
            >
              <summary className="ai-proposal-summary min-h-14 cursor-pointer px-3 py-2.5 marker:text-indigo-500">
                <span className="ml-1 inline-grid size-7 place-items-center rounded-lg bg-indigo-50 text-xs font-bold text-indigo-600">{transaction.sequence}</span>
                <span className="ml-2 inline-flex min-w-0 max-w-[calc(100%-3rem)] flex-wrap items-center gap-x-2 gap-y-1 align-middle">
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-bold text-[#141A35]">{transaction.title}</span>
                    <span className="block truncate text-xs text-[#52617A]">{transaction.transactionDate} · {formatMoney(amount)}</span>
                  </span>
                  {statusBadge(transaction)}
                </span>
              </summary>

              {editing && editDraft && editValidation ? (
                <ProposalEditor
                  transaction={editDraft}
                  accounts={accounts}
                  validation={editValidation}
                  saving={editSaving}
                  onChange={onEditDraftChange}
                  onCancel={onCancelEdit}
                  onSave={onSaveEdit}
                />
              ) : (
                <div className="border-t border-slate-100 px-3 py-3">
                  {transaction.status === 'NEEDS_CLARIFICATION' ? (
                    <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">
                      <p className="flex items-start gap-2 font-bold"><AlertTriangle className="mt-0.5 shrink-0" size={16} aria-hidden="true" /> {transaction.clarification?.question}</p>
                      <button type="button" onClick={onAnswerInConversation} className="mt-3 min-h-10 rounded-lg border border-amber-300 bg-white px-3 text-xs font-bold text-amber-900 hover:bg-amber-100">Jawab di percakapan</button>
                    </div>
                  ) : (
                    <>
                      <div className="ai-proposal-table-region max-w-full overflow-auto rounded-lg" role="region" aria-label={`Rincian jurnal transaksi ${transaction.sequence}`} tabIndex={0}>
                        <table className="ai-proposal-table w-full min-w-[27rem] text-sm">
                          <caption className="sr-only">Rincian akun, debit, dan kredit untuk {transaction.title}</caption>
                          <thead className="bg-slate-50 text-xs text-slate-500">
                            <tr>
                              <th scope="col" className="px-2 py-2 text-left">Akun CoA</th>
                              <th scope="col" className="px-2 py-2 text-right">Debit</th>
                              <th scope="col" className="px-2 py-2 text-right">Kredit</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100">
                            {transaction.lines.map((line) => (
                              <tr key={line.clientId}>
                                <th scope="row" className="px-2 py-2 text-left font-medium text-slate-800">
                                  <span className="block">{line.accountName}</span>
                                  <span className="block text-xs font-normal text-slate-500">{line.accountCode}</span>
                                </th>
                                <td className="px-2 py-2 text-right tabular-nums text-slate-700">{Number(line.debit) > 0 ? formatMoney(line.debit) : '—'}</td>
                                <td className="px-2 py-2 text-right tabular-nums text-slate-700">{Number(line.credit) > 0 ? formatMoney(line.credit) : '—'}</td>
                              </tr>
                            ))}
                          </tbody>
                          <tfoot className="border-t border-slate-200 font-bold text-slate-900">
                            <tr>
                              <th scope="row" className="px-2 py-2 text-left">Total</th>
                              <td className="px-2 py-2 text-right tabular-nums">{formatMoney(transaction.totalDebit)}</td>
                              <td className="px-2 py-2 text-right tabular-nums">{formatMoney(transaction.totalCredit)}</td>
                            </tr>
                          </tfoot>
                        </table>
                      </div>

                      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                        {balanced ? (
                          <p className="flex items-center gap-1.5 text-xs font-medium text-emerald-700"><CheckCircle2 size={16} aria-hidden="true" /> Debit dan kredit seimbang</p>
                        ) : (
                          <p className="flex items-center gap-1.5 text-xs font-medium text-rose-700"><AlertTriangle size={16} aria-hidden="true" /> {transaction.validationErrors[0] ?? 'Jurnal perlu koreksi'}</p>
                        )}
                        {!readOnly && (
                          <button type="button" onClick={() => onStartEdit(transaction)} className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 text-xs font-bold text-slate-700 hover:bg-slate-50">
                            <Edit3 size={15} aria-hidden="true" /> Edit jurnal
                          </button>
                        )}
                      </div>
                    </>
                  )}
                </div>
              )}
            </details>
          );
        })}
      </div>

      <footer className="border-t border-slate-100 px-3 py-3 sm:px-4">
        {saved ? (
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm font-bold text-violet-700">{snapshot.savedJournals.length} draf tersimpan</p>
            <button type="button" onClick={onOpenJournals} className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-[#4F39F6] px-4 text-sm font-bold text-white hover:bg-indigo-700">
              Buka Jurnal Umum <ExternalLink size={16} aria-hidden="true" />
            </button>
          </div>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-xs text-slate-500">{reason || 'Persetujuan menyimpan versi usulan yang sedang ditampilkan sebagai DRAFT.'}</p>
            <button type="button" disabled={actionLocked} onClick={onApprove} className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-[#4F39F6] px-4 text-sm font-bold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-300">
              <Save size={16} aria-hidden="true" />
              {status === 'SAVING'
                ? 'Menyimpan draf…'
                : snapshot.transactions.length === 1
                  ? 'Simpan sebagai draf'
                  : `Simpan ${snapshot.transactions.length} draf`}
            </button>
          </div>
        )}
      </footer>
    </section>
  );
}
