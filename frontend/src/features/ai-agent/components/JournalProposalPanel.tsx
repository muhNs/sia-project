import { formatLedgerCurrency } from '@/features/ledger/ledger.format';
import { Modal } from '@/components/ui/Modal';
import { AlertTriangle, CheckCircle2, Edit3, ExternalLink, Info, Save } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import type {
  AccountOption,
  DraftJournalInput,
  JournalTransactionValidation,
} from '@/features/journals/types/journal.types';
import type {
  AgentThreadSnapshot,
  AgentThreadStatus,
  AgentTransaction,
  AgentTransactionSelectionAction,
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
  canAct: boolean;
  canEdit: boolean;
  busy: boolean;
  change: { ids: string[]; notice: string } | null;
  onChangeTransactions: (threadId: string, action: AgentTransactionSelectionAction) => Promise<AgentThreadSnapshot | null>;
  onStartEdit: (transaction: AgentTransaction) => void;
  onEditDraftChange: (transaction: DraftJournalInput) => void;
  onCancelEdit: () => void;
  onSaveEdit: () => void;
  onAnswerInConversation: () => void;
  onApprove: () => void;
  onOpenJournals: () => void;
}

function formatMoney(value: string | null) {
  return value === null ? '—' : formatLedgerCurrency(value);
}

function statusBadge(transaction: AgentTransaction) {
  if (transaction.status === 'CANCELLED') {
    return <span className="rounded-md bg-slate-100 px-2 py-1 text-xs font-bold text-slate-700">Dibatalkan</span>;
  }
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

interface SelectionConfirmation {
  action: AgentTransactionSelectionAction['action'];
  proposalVersion: number;
  targets: AgentTransaction[];
}

export function JournalProposalPanel({
  snapshot,
  status,
  accounts,
  editingTransactionId,
  editDraft,
  editValidation,
  editSaving,
  canAct,
  canEdit,
  busy,
  change,
  onChangeTransactions,
  onStartEdit,
  onEditDraftChange,
  onCancelEdit,
  onSaveEdit,
  onAnswerInConversation,
  onApprove,
  onOpenJournals,
}: JournalProposalPanelProps) {
  const [openTransactions, setOpenTransactions] = useState<Record<string, boolean>>({});
  const [selection, setSelection] = useState<{ version: number; ids: string[] }>();
  const [confirmation, setConfirmation] = useState<SelectionConfirmation | null>(null);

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

  const counts = snapshot.transactionSummary;
  const saved = snapshot.status === 'DRAFT_SAVED';
  const finished = saved || snapshot.status === 'CANCELLED';
  const allCancelled = counts.total > 0 && counts.active === 0;
  const selected = selection?.version === snapshot.proposalVersion ? selection.ids : [];
  const selectedActive = snapshot.transactions.filter((item) => item.status !== 'CANCELLED' && selected.includes(item.transactionId));
  const selectedCancelled = snapshot.transactions.filter((item) => item.status === 'CANCELLED' && selected.includes(item.transactionId));
  const controlsLocked = busy || Boolean(editingTransactionId);
  const restoring = confirmation?.action === 'restore_transaction';
  const confirmLabel = restoring ? 'Pulihkan transaksi' : 'Batalkan transaksi';
  const savedByTransaction = new Map(snapshot.savedJournals.map((journal) => [journal.transactionId, journal]));
  const defaultOpenId = snapshot.transactions.find((item) => item.status === 'READY_FOR_REVIEW')?.transactionId
    ?? snapshot.transactions[0]?.transactionId;
  const actionLocked = !canAct || !snapshot.canApprove || counts.active === 0 || controlsLocked;

  function confirmSelection(action: SelectionConfirmation['action'], targets: AgentTransaction[]) {
    if (!snapshot || !canAct || controlsLocked || !targets.length) return;
    setConfirmation({ action, targets, proposalVersion: snapshot.proposalVersion });
  }

  async function submitSelection() {
    if (!snapshot || !confirmation || !canAct || controlsLocked) return;
    await onChangeTransactions(snapshot.threadId, {
      action: confirmation.action,
      proposalVersion: confirmation.proposalVersion,
      transactionIds: confirmation.targets.map((item) => item.transactionId),
    });
    setConfirmation(null);
    setSelection(undefined);
  }

  return (
    <section id="ai-proposals" className="flex min-h-[32rem] min-w-0 flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm" aria-labelledby="proposal-panel-heading">
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-3 py-4 sm:px-4">
        <h2 id="proposal-panel-heading" className="text-base font-bold text-[#141A35]">Usulan jurnal</h2>
        <p className="text-xs font-semibold text-slate-700">
          <span>{counts.active} aktif · {counts.cancelled} dibatalkan · {counts.total} total</span>
          {!finished && <span className="text-emerald-700"> · {counts.valid}/{counts.active} siap ditinjau</span>}
          {!finished && counts.needsClarification > 0 && <span className="text-amber-800"> · {counts.needsClarification} perlu klarifikasi</span>}
          {!finished && counts.needsCorrection > 0 && <span className="text-rose-700"> · {counts.needsCorrection} perlu koreksi</span>}
          {!saved && snapshot.proposalVersion > 0 && <span className="font-normal text-slate-500"> · Versi {snapshot.proposalVersion}</span>}
          {saved && <span className="text-violet-700"> · {snapshot.savedJournals.length} draf tersimpan</span>}
        </p>
      </header>

      <div className="space-y-2 border-b border-slate-100 px-3 py-3 text-xs text-slate-600 sm:px-4">
        <dl className="flex flex-wrap gap-x-4 gap-y-1 tabular-nums">
          <div className="flex gap-1.5"><dt>Debit aktif</dt><dd className="font-semibold text-slate-900">{formatMoney(counts.totalDebit)}</dd></div>
          <div className="flex gap-1.5"><dt>Kredit aktif</dt><dd className="font-semibold text-slate-900">{formatMoney(counts.totalCredit)}</dd></div>
        </dl>
        {allCancelled && <p className="font-semibold text-slate-800">Semua transaksi dibatalkan{canAct ? '. Pulihkan transaksi untuk melanjutkan.' : '.'}</p>}
        {counts.ready && !finished && <p className="font-semibold text-emerald-700">Batch siap disetujui</p>}
        <div role="status" className={change?.notice ? 'font-semibold text-indigo-700' : 'sr-only'}>{change?.notice}</div>
        {canAct && (counts.active > 1 || counts.cancelled > 1) && (
          <div className="flex flex-wrap gap-2">
            {counts.active > 1 && (
              <button type="button" disabled={controlsLocked || !selectedActive.length}
                onClick={() => confirmSelection('cancel_transaction', selectedActive)}
                className="min-h-10 rounded-lg border border-rose-200 px-3 font-bold text-rose-700 hover:bg-rose-50 disabled:opacity-60">
                Batalkan yang dipilih{selectedActive.length > 0 && ` (${selectedActive.length})`}
              </button>
            )}
            {counts.cancelled > 1 && (
              <button type="button" disabled={controlsLocked || !selectedCancelled.length}
                onClick={() => confirmSelection('restore_transaction', selectedCancelled)}
                className="min-h-10 rounded-lg border border-indigo-200 px-3 font-bold text-indigo-700 hover:bg-indigo-50 disabled:opacity-60">
                Pulihkan yang dipilih{selectedCancelled.length > 0 && ` (${selectedCancelled.length})`}
              </button>
            )}
          </div>
        )}
      </div>

      <div className="min-w-0 flex-1 space-y-2.5 p-2.5 sm:p-3">
        {snapshot.transactions.map((transaction) => {
          const storedOpen = openTransactions[transaction.transactionId];
          const isOpen = editingTransactionId === transaction.transactionId
            || (storedOpen ?? transaction.transactionId === defaultOpenId);
          const amount = transaction.totalDebit;
          const cancelled = transaction.status === 'CANCELLED';
          const savedJournal = cancelled ? undefined : savedByTransaction.get(transaction.transactionId);
          const balanced = transaction.status === 'READY_FOR_REVIEW'
            && transaction.validationErrors.length === 0
            && transaction.totalDebit !== null && transaction.totalDebit === transaction.totalCredit;
          const editing = canEdit && !cancelled && editingTransactionId === transaction.transactionId;
          const checked = selected.includes(transaction.transactionId);
          const groupSize = cancelled ? counts.cancelled : counts.active;
          const selectedCount = cancelled ? selectedCancelled.length : selectedActive.length;
          const selectionVerb = cancelled ? 'dipulihkan' : 'dibatalkan';
          const questions = transaction.clarification?.question.split('\n') ?? [];
          const issues = transaction.validationErrors.filter((issue) => !questions.includes(issue));

          return (
            <article key={transaction.transactionId} aria-label={`Transaksi ${transaction.sequence}`}
              className={`min-w-0 overflow-hidden rounded-xl border bg-white ${change?.ids.includes(transaction.transactionId) ? 'border-indigo-400' : 'border-slate-200'}`}>
            <details
              open={isOpen}
              onToggle={(event) => {
                const open = event.currentTarget.open;
                if (!editing || open) {
                  setOpenTransactions((current) => ({ ...current, [transaction.transactionId]: open }));
                }
              }}
              className="min-w-0"
            >
              <summary className="ai-proposal-summary min-h-14 cursor-pointer px-3 py-2.5 marker:text-indigo-500">
                <span className="ml-1 inline-grid size-7 place-items-center rounded-lg bg-indigo-50 text-xs font-bold text-indigo-600">{transaction.sequence}</span>
                <span className="ml-2 inline-flex min-w-0 max-w-[calc(100%-3rem)] flex-wrap items-center gap-x-2 gap-y-1 align-middle">
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-bold text-[#141A35]">{transaction.title}</span>
                    <span className="block truncate text-xs text-[#52617A]">{transaction.transactionDate} · {formatMoney(amount)}</span>
                    {!!transaction.referenceIds?.length && <span className="text-xs text-indigo-700">{transaction.referenceIds.length} contoh digunakan</span>}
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
                  {cancelled && <p className="mb-2 break-words text-sm text-slate-700">{transaction.description}</p>}
                  {!finished && !cancelled && transaction.clarification && (
                    <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">
                      <p className="flex items-start gap-2 whitespace-pre-line font-bold"><AlertTriangle className="mt-0.5 shrink-0" size={16} aria-hidden="true" /> {transaction.clarification.question}</p>
                      {canAct && <button type="button" disabled={busy} onClick={onAnswerInConversation} className="mt-3 min-h-10 rounded-lg border border-amber-300 bg-white px-3 text-xs font-bold text-amber-900 hover:bg-amber-100 disabled:opacity-60">Jawab di percakapan</button>}
                    </div>
                  )}
                  {!transaction.lines.length && (finished || cancelled) && <p className="text-sm text-slate-600">Belum ada rincian jurnal.</p>}
                  {transaction.lines.length > 0 && (
                      <div className="ai-proposal-table-region max-w-full overflow-auto rounded-lg" role="region" aria-label={`Rincian jurnal transaksi ${transaction.sequence}`} tabIndex={0}>
                        <table className="ai-proposal-table w-full min-w-[19rem] text-[13px]">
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
                                <td className="whitespace-nowrap px-2 py-2 text-right tabular-nums text-slate-700">{Number(line.debit) > 0 ? formatMoney(line.debit) : '—'}</td>
                                <td className="whitespace-nowrap px-2 py-2 text-right tabular-nums text-slate-700">{Number(line.credit) > 0 ? formatMoney(line.credit) : '—'}</td>
                              </tr>
                            ))}
                          </tbody>
                          <tfoot className="border-t border-slate-200 font-bold text-slate-900">
                            <tr>
                              <th scope="row" className="px-2 py-2 text-left">Total</th>
                              <td className="whitespace-nowrap px-2 py-2 text-right tabular-nums">{formatMoney(transaction.totalDebit)}</td>
                              <td className="whitespace-nowrap px-2 py-2 text-right tabular-nums">{formatMoney(transaction.totalCredit)}</td>
                            </tr>
                          </tfoot>
                        </table>
                      </div>
                  )}
                  {!cancelled && !finished && (
                      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                        {balanced ? (
                          <p className="flex items-center gap-1.5 text-xs font-medium text-emerald-700"><CheckCircle2 size={16} aria-hidden="true" /> Debit dan kredit seimbang</p>
                        ) : issues.length > 0 && (
                          <ul className="list-disc space-y-1 pl-4 text-xs font-medium text-rose-700">
                            {issues.map((issue, index) => <li key={index}>{issue}</li>)}
                          </ul>
                        )}
                        {canEdit && transaction.status !== 'NEEDS_CLARIFICATION' && (
                          <button type="button" disabled={controlsLocked} onClick={() => onStartEdit(transaction)} className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 text-xs font-bold text-slate-700 hover:bg-slate-50 disabled:opacity-60">
                            <Edit3 size={15} aria-hidden="true" /> Edit jurnal
                          </button>
                        )}
                      </div>
                  )}
                </div>
              )}
            </details>
            {(canAct || savedJournal) && (
              <div className="flex flex-wrap items-center justify-between gap-x-3 border-t border-slate-100 px-3 py-1.5">
                {canAct && groupSize > 1 && (
                  <label className="inline-flex min-h-10 cursor-pointer items-center gap-2 text-xs font-medium text-slate-700">
                    <input type="checkbox" checked={checked} disabled={controlsLocked || (!checked && selectedCount === 100)}
                      aria-label={`Pilih transaksi ${transaction.sequence} untuk ${selectionVerb}`}
                      className="size-4 accent-indigo-600"
                      onChange={(event) => setSelection({
                        version: snapshot.proposalVersion,
                        ids: event.target.checked ? [...selected, transaction.transactionId] : selected.filter((id) => id !== transaction.transactionId),
                      })} />
                    Pilih untuk {selectionVerb}
                  </label>
                )}
                {canAct && (
                  <button type="button" disabled={controlsLocked}
                    onClick={() => confirmSelection(cancelled ? 'restore_transaction' : 'cancel_transaction', [transaction])}
                    className={`ml-auto min-h-10 rounded-lg px-2 text-xs font-bold hover:bg-slate-50 disabled:opacity-60 ${cancelled ? 'text-indigo-700' : 'text-rose-700'}`}>
                    {cancelled ? 'Pulihkan transaksi' : 'Batalkan transaksi'}
                  </button>
                )}
                {savedJournal && <Link className="inline-flex min-h-10 items-center gap-2 text-xs font-bold text-indigo-700 underline"
                  to={'/journals?journalId=' + savedJournal.journalId}>
                  {savedJournal.journalCode} <ExternalLink size={14} aria-hidden="true" />
                </Link>}
              </div>
            )}
            </article>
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
        ) : !finished && (
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-xs text-slate-500">{editingTransactionId
              ? 'Simpan atau batalkan perubahan jurnal terlebih dahulu.'
              : 'Persetujuan menyimpan usulan aktif sebagai draf.'}</p>
            <button type="button" disabled={actionLocked} onClick={onApprove} className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-[#4F39F6] px-4 text-sm font-bold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-300">
              <Save size={16} aria-hidden="true" />
              {status === 'SAVING'
                ? 'Menyimpan draf…'
                : counts.active > 1 ? `Simpan ${counts.active} draf` : 'Simpan sebagai draf'}
            </button>
          </div>
        )}
      </footer>
      <Modal open={Boolean(confirmation)} title={`${confirmLabel}?`} maxWidthClass="sm:max-w-lg"
        dismissible={!busy} onClose={() => { if (!busy) setConfirmation(null); }}
        description={restoring
          ? 'Usulan yang dipilih kembali ke batch aktif dan statusnya akan divalidasi ulang.'
          : 'Usulan yang dipilih akan dikeluarkan dari batch aktif. Anda dapat memulihkannya sebelum sesi selesai.'}
        footer={<div className="flex flex-wrap justify-end gap-2 text-sm">
          <button type="button" ref={(button) => { button?.setAttribute('autofocus', ''); }}
            disabled={busy} onClick={() => setConfirmation(null)}
            className="min-h-10 rounded-lg border border-slate-300 px-4 font-semibold disabled:opacity-60">Kembali</button>
          <button type="button" disabled={busy || !canAct} onClick={() => void submitSelection()}
            className={`min-h-10 rounded-lg px-4 font-semibold text-white disabled:opacity-60 ${restoring ? 'bg-indigo-600' : 'bg-rose-700'}`}>
            {busy ? (restoring ? 'Memulihkan…' : 'Membatalkan…') : confirmLabel}
          </button>
        </div>}>
        <ul className="space-y-2 text-sm">
          {confirmation?.targets.map((item) => (
            <li key={item.transactionId} className="break-words"><strong>Transaksi {item.sequence}</strong> · {item.description}</li>
          ))}
        </ul>
      </Modal>
    </section>
  );
}
