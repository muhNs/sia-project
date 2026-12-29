import { BookOpen } from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useOutletContext } from 'react-router-dom';
import { useApiRead } from '@/shared/api/useApiRead';
import { Modal } from '@/components/ui/Modal';
import { getActiveReferenceCount } from '@/features/journal-references/api/reference.api';
import { useJournalAccountOptions } from '@/features/journals/hooks/useJournalAccountOptions';
import { validateJournal } from '@/features/journals/journal.validation';
import type { DraftJournalInput } from '@/features/journals/types/journal.types';
import { toEditorTransaction } from '../api/aiAssistant.api';
import { AssistantConversation } from '../components/AssistantConversation';
import { ChatHistoryPanel } from '../components/ChatHistoryPanel';
import { JournalProposalPanel } from '../components/JournalProposalPanel';
import { useAgentThread } from '../hooks/useAgentThread';
import type { AgentTransaction } from '../types/aiAssistant.types';

interface AppLayoutContext {
  aiHistoryOpen: boolean;
  closeAiHistory: () => void;
}

export function AgentPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const { aiHistoryOpen, closeAiHistory } = useOutletContext<AppLayoutContext>();
  const initialMessage = typeof location.state?.initialMessage === 'string' ? location.state.initialMessage : '';
  const [confirmCancel, setConfirmCancel] = useState<string | null>(null);
  const [prompt, setPrompt] = useState(initialMessage);
  const [editor, setEditor] = useState<{ threadId: string; version: number; transactionId: string } | null>(null);
  const [editDrafts, setEditDrafts] = useState<Record<string, DraftJournalInput>>({});
  const proposalRef = useRef<HTMLDivElement>(null);
  const conversationRef = useRef<HTMLDivElement>(null);
  const promptRequest = useRef(0);
  const { accounts, loading: accountsLoading, error: accountsError } = useJournalAccountOptions();
  const linkedThreadId = typeof location.state?.threadId === 'string' ? location.state.threadId : undefined;
  const agent = useAgentThread(accounts, linkedThreadId);
  const references = useApiRead(getActiveReferenceCount);
  const [chosenTarget, setChosenTarget] = useState<{ threadId: string; transactionId: string }>();
  const activeTransactions = agent.snapshot?.transactions.filter((item) => item.status !== 'CANCELLED') ?? [];
  const activeTarget = chosenTarget && chosenTarget.threadId === agent.snapshot?.threadId
    && activeTransactions.some((transaction) => transaction.transactionId === chosenTarget.transactionId)
    ? chosenTarget.transactionId : '';
  const isBatch = (agent.snapshot?.transactions.length ?? 0) > 1;

  useEffect(() => {
    if (chosenTarget?.transactionId && !activeTarget) {
      queueMicrotask(() => setChosenTarget((current) => current === chosenTarget ? undefined : current));
    }
  }, [activeTarget, chosenTarget]);

  const editingTransactionId = editor && agent.snapshot && agent.canEdit
    && editor.threadId === agent.snapshot.threadId && editor.version === agent.snapshot.proposalVersion
    && activeTransactions.some((item) => item.transactionId === editor.transactionId)
    ? editor.transactionId : null;
  const activeEditKey = editingTransactionId && editor
    ? `${editor.threadId}:${editor.version}:${editingTransactionId}` : '';
  const editDraft = activeEditKey ? editDrafts[activeEditKey] ?? null : null;
  const editValidation = useMemo(
    () => editDraft ? validateJournal(editDraft, accounts) : null,
    [editDraft, accounts],
  );
  const clarification = agent.canAct
    ? activeTransactions.find((item) => item.status === 'NEEDS_CLARIFICATION' && (!isBatch || item.transactionId === activeTarget)) ?? null
    : null;
  const domainQuestion = agent.snapshot?.status === 'NEEDS_CLARIFICATION' ? agent.snapshot.domainQuestion : null;
  const finished = agent.snapshot?.status === 'DRAFT_SAVED' || agent.snapshot?.status === 'CANCELLED';
  const scrollBehavior = window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';

  async function submitPrompt() {
    const message = prompt.trim();
    if (!message || agent.operation || agent.reloadThreadId || (agent.snapshot && !agent.canAct)) return;
    const request = ++promptRequest.current;
    setPrompt('');
    const result = agent.snapshot ? await agent.clarify(activeTarget || undefined, message) : await agent.sendMessage(message);
    if (!result && promptRequest.current === request) setPrompt(message);
  }

  function startEdit(transaction: AgentTransaction) {
    if (!agent.snapshot || !agent.canEdit || agent.operation || transaction.status === 'CANCELLED') return;
    const { threadId, proposalVersion: version } = agent.snapshot;
    const key = `${threadId}:${version}:${transaction.transactionId}`;
    setEditDrafts((current) => current[key]
      ? current
      : { ...current, [key]: toEditorTransaction(transaction) });
    setEditor({ threadId, version, transactionId: transaction.transactionId });
  }

  function updateEditDraft(transaction: DraftJournalInput) {
    if (!activeEditKey) return;
    setEditDrafts((current) => ({ ...current, [activeEditKey]: transaction }));
  }

  async function saveEdit() {
    if (!editingTransactionId || !editDraft || !editValidation?.isValid || agent.operation) return;
    const result = await agent.saveEdit(editingTransactionId, editDraft);
    if (!result) return;
    setEditDrafts((current) => {
      const next = { ...current };
      delete next[activeEditKey];
      return next;
    });
    setEditor(null);
  }

  function selectThread(threadId: string) {
    if (threadId === agent.snapshot?.threadId && !agent.reloadThreadId) return;
    promptRequest.current++;
    setConfirmCancel(null);
    setEditor(null);
    setEditDrafts({});
    setChosenTarget(undefined);
    setPrompt('');
    void agent.selectThread(threadId);
  }

  function newThread() {
    if (agent.operation) return;
    promptRequest.current++;
    setConfirmCancel(null);
    agent.newThread();
    setEditor(null);
    setEditDrafts({});
    setChosenTarget(undefined);
    setPrompt('');
  }

  const statusMessage = agent.progressMessage ?? ({
    saving: 'Menyimpan draf jurnal…',
    editing: 'Memvalidasi perubahan jurnal…',
    clarifying: 'Menerapkan jawaban klarifikasi…',
    cancel_transaction: 'Membatalkan transaksi…',
    restore_transaction: 'Memulihkan transaksi…',
    cancelling: 'Membatalkan sesi…',
    retrying: 'Mengulangi proses AI…',
    model: 'Memperbarui model AI…',
    loading: 'Memuat sesi AI…',
    processing: '',
  }[agent.operation ?? 'processing']);

  return (
    <main className="ai-agent-page custom-scrollbar min-w-0 flex-1 overflow-y-auto bg-[#F8FAFC] p-3 sm:p-4 lg:p-5">
      <div className="mx-auto max-w-[100rem]">
        {(accountsError || agent.error) && (
          <div role="alert" className="mb-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
            <span>{agent.error || accountsError}</span>
            {agent.error && <button type="button" onClick={agent.clearError} className="min-h-10 rounded-lg border border-rose-300 bg-white px-3 text-xs font-bold">Tutup</button>}
          </div>
        )}
        {!accountsLoading && !accountsError && !accounts.length && <p className="mb-3 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">Tambahkan akun aktif untuk memulai. <Link to="/coa" className="underline">Buka CoA</Link></p>}
        <p className="sr-only" role="status" aria-live="polite">{statusMessage}</p>

        <div className="mb-3 flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white p-3">
          <label className="flex items-center gap-2 text-sm font-semibold text-slate-700">
            Model AI
            <select
              aria-label="Model AI"
              value={agent.selectedModelKey}
              onChange={(event) => void agent.changeModel(event.target.value)}
              disabled={Boolean(agent.operation) || Boolean(agent.reloadThreadId) || finished || !agent.models.length}
              className="min-h-10 max-w-64 rounded-lg border border-slate-300 bg-white px-3 text-sm disabled:opacity-60"
            >
              {!agent.selectedModelKey && <option value="">{agent.models.length ? 'Pilih model' : 'Model belum tersedia'}</option>}
              {agent.selectedModelKey && !agent.models.some((model) => model.modelKey === agent.selectedModelKey) && (
                <option value={agent.selectedModelKey}>{agent.selectedModelKey} (tidak tersedia)</option>
              )}
              {agent.models.map((model) => <option key={model.modelKey} value={model.modelKey}>{model.label}</option>)}
            </select>
          </label>
          <button type="button" onClick={newThread} disabled={Boolean(agent.operation)} className="min-h-10 rounded-lg border border-slate-300 px-3 text-sm font-semibold text-indigo-700 disabled:opacity-60">Chat Baru</button>
          {references.data !== null && <Link to="/journal-references" className="text-sm text-indigo-700 underline">
            {references.loading ? 'Memuat referensi…' : references.error ? 'Referensi belum dapat dimuat'
              : references.data ? references.data + ' referensi aktif' : 'Belum ada referensi (opsional)'}
          </Link>}
          {agent.reloadThreadId && (
            <button type="button" disabled={Boolean(agent.operation)} onClick={() => void agent.reloadThread()}
              className="min-h-10 rounded-lg border border-indigo-200 px-3 text-sm font-bold text-indigo-700 disabled:opacity-60">Muat ulang sesi</button>
          )}
          {agent.snapshot?.canRetry && !agent.reloadThreadId && (
            <button type="button" disabled={Boolean(agent.operation)} onClick={() => void agent.retry()} className="min-h-10 rounded-lg bg-indigo-600 px-3 text-sm font-bold text-white disabled:opacity-60">Coba ulang proses</button>
          )}
          {agent.snapshot && agent.canAct && (
            <button type="button" disabled={Boolean(agent.operation)} onClick={() => setConfirmCancel(agent.snapshot!.threadId)} className="min-h-10 rounded-lg border border-rose-200 px-3 text-sm font-semibold text-rose-700 disabled:opacity-60">Batalkan sesi</button>
          )}
          {finished && <span role="status" className="text-sm text-slate-600">{agent.snapshot?.status === 'CANCELLED' ? 'Sesi dibatalkan.' : 'Draf jurnal tersimpan.'}</span>}
          {!agent.models.length && !agent.operation && <p className="text-sm text-amber-800">Belum ada model AI yang tersedia. Periksa konfigurasi model di backend.</p>}
        </div>

        <div className="ai-agent-grid min-w-0 items-start">
          <div ref={conversationRef} className="min-w-0">
            {isBatch && agent.canAct && agent.snapshot && <label className="mb-2 flex flex-wrap items-center gap-2 text-sm font-medium text-slate-700">
              Target revisi <select disabled={!!agent.operation} value={activeTarget} className="min-w-0 max-w-full rounded-lg border border-slate-200 bg-white px-2 py-1.5"
                onChange={(event) => setChosenTarget({ threadId: agent.snapshot!.threadId, transactionId: event.target.value })}>
                <option value="">Tentukan dalam pesan</option>
                {activeTransactions.map((transaction) => <option key={transaction.transactionId} value={transaction.transactionId}>Transaksi {transaction.sequence} · {transaction.title}</option>)}
              </select>
            </label>}
            <AssistantConversation
              messages={agent.snapshot?.messages ?? []}
              pendingMessage={agent.pendingMessage}
              clarification={clarification}
              domainQuestion={domainQuestion}
              closed={agent.unknownCreate || Boolean(agent.reloadThreadId) || Boolean(agent.snapshot && !agent.canAct)}
              value={prompt}
              status={agent.uiStatus}
              progressMessage={statusMessage}
              accountsReady={Boolean(agent.snapshot) || (!accountsLoading && !accountsError && accounts.length > 0 && Boolean(agent.selectedModelKey))}
              hasTransactions={Boolean(agent.snapshot?.transactions.length)}
              onValueChange={setPrompt}
              onSubmit={() => void submitPrompt()}
              onExample={setPrompt}
              onClarificationOption={(answer) => void agent.clarify(activeTarget || clarification?.transactionId, answer)}
              onReview={() => proposalRef.current?.scrollIntoView({ behavior: scrollBehavior, block: 'start' })}
            />
            <button type="button" onClick={() => navigate('/journals/create')} className="mt-3 inline-flex min-h-11 items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 text-xs font-bold text-slate-700 hover:bg-slate-50">
              <BookOpen size={16} aria-hidden="true" /> Input manual di Jurnal Umum
            </button>
          </div>

          <div ref={proposalRef} className="min-w-0 scroll-mt-3">
            <JournalProposalPanel
              key={agent.snapshot?.threadId}
              snapshot={agent.snapshot}
              status={agent.uiStatus}
              accounts={accounts}
              editingTransactionId={editingTransactionId}
              editDraft={editDraft}
              editValidation={editValidation}
              editSaving={Boolean(agent.operation)}
              canAct={agent.canAct}
              canEdit={agent.canEdit}
              busy={Boolean(agent.operation)}
              change={agent.change}
              onChangeTransactions={agent.changeTransactions}
              onStartEdit={startEdit}
              onEditDraftChange={updateEditDraft}
              onCancelEdit={() => setEditor(null)}
              onSaveEdit={() => void saveEdit()}
              onAnswerInConversation={() => conversationRef.current?.scrollIntoView({ behavior: scrollBehavior, block: 'start' })}
              onApprove={() => void agent.approve()}
              onOpenJournals={() => navigate('/journals')}
            />
          </div>

          <ChatHistoryPanel
            items={agent.history}
            total={agent.historyTotal}
            loadingMore={agent.historyLoading}
            busy={Boolean(agent.operation)}
            onLoadMore={() => void agent.loadMoreHistory()}
            activeThreadId={agent.snapshot?.threadId}
            dialogOpen={aiHistoryOpen}
            onCloseDialog={closeAiHistory}
            onNewThread={newThread}
            onSelectThread={selectThread}
          />
        </div>
      </div>
      <Modal open={Boolean(confirmCancel && confirmCancel === agent.snapshot?.threadId)} title="Batalkan sesi AI?" maxWidthClass="sm:max-w-lg"
        dismissible={!agent.operation} onClose={() => setConfirmCancel(null)}>
        <p className="text-sm">Semua usulan dalam sesi ini akan ditutup. Usulan tidak dapat dipulihkan atau disetujui setelah sesi ditutup.</p>
        <div className="mt-4 flex justify-end gap-3 text-sm">
          <button type="button" ref={(button) => { button?.setAttribute('autofocus', ''); }}
            disabled={!!agent.operation} onClick={() => setConfirmCancel(null)}>Kembali</button>
          <button type="button" disabled={!!agent.operation || !agent.canAct}
            onClick={() => void agent.cancel().then(() => setConfirmCancel(null))}
            className="rounded-lg bg-rose-700 px-4 py-2 text-white disabled:opacity-50">
            {agent.operation === 'cancelling' ? 'Membatalkan sesi…' : 'Batalkan sesi'}
          </button>
        </div>
      </Modal>
    </main>
  );
}
