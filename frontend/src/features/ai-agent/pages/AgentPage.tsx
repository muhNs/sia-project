import { BookOpen } from 'lucide-react';
import { useMemo, useRef, useState } from 'react';
import { useLocation, useNavigate, useOutletContext } from 'react-router-dom';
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
  const [prompt, setPrompt] = useState(initialMessage);
  const [editingTransactionId, setEditingTransactionId] = useState<string | null>(null);
  const [editDrafts, setEditDrafts] = useState<Record<string, DraftJournalInput>>({});
  const proposalRef = useRef<HTMLDivElement>(null);
  const conversationRef = useRef<HTMLDivElement>(null);
  const { accounts, loading: accountsLoading, error: accountsError } = useJournalAccountOptions();
  const agent = useAgentThread(accounts);

  const activeEditKey = agent.snapshot && editingTransactionId
    ? `${agent.snapshot.threadId}:${editingTransactionId}`
    : '';
  const editDraft = activeEditKey ? editDrafts[activeEditKey] ?? null : null;
  const editValidation = useMemo(
    () => editDraft ? validateJournal(editDraft, accounts) : null,
    [editDraft, accounts],
  );
  const clarification = agent.snapshot?.transactions.find((item) => item.status === 'NEEDS_CLARIFICATION') ?? null;
  const domainQuestion = agent.snapshot?.status === 'NEEDS_CLARIFICATION' ? agent.snapshot.domainQuestion : null;
  const finished = agent.snapshot?.status === 'DRAFT_SAVED' || agent.snapshot?.status === 'CANCELLED';
  const scrollBehavior = window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';

  async function submitPrompt() {
    const message = prompt.trim();
    if (!message || agent.operation) return;
    setPrompt('');
    if (clarification || domainQuestion) {
      const result = await agent.clarify(domainQuestion ? undefined : clarification?.transactionId, message);
      if (!result) setPrompt(message);
      return;
    }
    const result = await agent.sendMessage(message);
    if (!result) setPrompt(message);
  }

  function startEdit(transaction: AgentTransaction) {
    if (!agent.snapshot) return;
    const key = `${agent.snapshot.threadId}:${transaction.transactionId}`;
    setEditDrafts((current) => current[key]
      ? current
      : { ...current, [key]: toEditorTransaction(transaction) });
    setEditingTransactionId(transaction.transactionId);
  }

  function updateEditDraft(transaction: DraftJournalInput) {
    if (!activeEditKey) return;
    setEditDrafts((current) => ({ ...current, [activeEditKey]: transaction }));
  }

  async function saveEdit() {
    if (!editingTransactionId || !editDraft || !editValidation?.isValid) return;
    const result = await agent.saveEdit(editingTransactionId, editDraft);
    if (!result) return;
    setEditDrafts((current) => {
      const next = { ...current };
      delete next[activeEditKey];
      return next;
    });
    setEditingTransactionId(null);
  }

  function selectThread(threadId: string) {
    if (agent.operation) return;
    setEditingTransactionId(null);
    setPrompt('');
    void agent.selectThread(threadId);
  }

  function newThread() {
    if (agent.operation) return;
    agent.newThread();
    setEditingTransactionId(null);
    setPrompt('');
  }

  const statusMessage = agent.operation === 'saving'
    ? 'Menyimpan draf jurnal.'
    : agent.operation === 'editing'
      ? 'Memvalidasi perubahan jurnal.'
      : agent.operation === 'clarifying'
        ? 'Menerapkan jawaban klarifikasi.'
        : '';

  return (
    <main className="ai-agent-page custom-scrollbar min-w-0 flex-1 overflow-y-auto bg-[#F8FAFC] p-3 sm:p-4 lg:p-5">
      <div className="mx-auto max-w-[100rem]">
        {(accountsError || agent.error) && (
          <div role="alert" className="mb-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
            <span>{accountsError || agent.error}</span>
            {agent.error && <button type="button" onClick={agent.clearError} className="min-h-10 rounded-lg border border-rose-300 bg-white px-3 text-xs font-bold">Tutup</button>}
          </div>
        )}
        <p className="sr-only" role="status" aria-live="polite">{statusMessage}</p>

        <div className="mb-3 flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white p-3">
          <label className="flex items-center gap-2 text-sm font-semibold text-slate-700">
            Model AI
            <select
              value={agent.selectedModelKey}
              onChange={(event) => void agent.changeModel(event.target.value)}
              disabled={Boolean(agent.operation) || finished || !agent.models.length}
              className="min-h-10 max-w-64 rounded-lg border border-slate-300 bg-white px-3 text-sm disabled:opacity-60"
            >
              {!agent.models.length && <option value="">Model belum tersedia</option>}
              {agent.selectedModelKey && !agent.models.some((model) => model.modelKey === agent.selectedModelKey) && (
                <option value={agent.selectedModelKey}>{agent.selectedModelKey} (tidak tersedia)</option>
              )}
              {agent.models.map((model) => <option key={model.modelKey} value={model.modelKey}>{model.label}</option>)}
            </select>
          </label>
          {agent.snapshot?.canRetry && (
            <button type="button" disabled={Boolean(agent.operation)} onClick={() => void agent.retry()} className="min-h-10 rounded-lg bg-indigo-600 px-3 text-sm font-bold text-white disabled:opacity-60">Coba ulang proses</button>
          )}
          {agent.snapshot && !finished && !agent.snapshot.canRetry && agent.snapshot.status !== 'PROCESSING' && (
            <button type="button" disabled={Boolean(agent.operation)} onClick={() => void agent.cancel()} className="min-h-10 rounded-lg border border-rose-200 px-3 text-sm font-semibold text-rose-700 disabled:opacity-60">Batalkan sesi</button>
          )}
          {finished && <span role="status" className="text-sm text-slate-600">{agent.snapshot?.status === 'CANCELLED' ? 'Sesi dibatalkan.' : 'Draf jurnal tersimpan.'}</span>}
          {!agent.models.length && !agent.operation && <p className="text-sm text-amber-800">Belum ada model AI yang tersedia. Periksa konfigurasi model di backend.</p>}
        </div>

        <div className="ai-agent-grid min-w-0 items-start">
          <div ref={conversationRef} className="min-w-0">
            <AssistantConversation
              messages={agent.snapshot?.messages ?? []}
              pendingMessage={agent.pendingMessage}
              clarification={clarification}
              domainQuestion={domainQuestion}
              closed={finished || Boolean(agent.snapshot?.canRetry)}
              value={prompt}
              status={agent.uiStatus}
              accountsReady={!accountsLoading && !accountsError && accounts.length > 0 && (Boolean(clarification || domainQuestion) || agent.models.length > 0)}
              hasTransactions={Boolean(agent.snapshot?.transactions.length)}
              onValueChange={setPrompt}
              onSubmit={() => void submitPrompt()}
              onExample={setPrompt}
              onClarificationOption={(answer) => void agent.clarify(clarification?.transactionId ?? '', answer)}
              onReview={() => proposalRef.current?.scrollIntoView({ behavior: scrollBehavior, block: 'start' })}
            />
            <button type="button" onClick={() => navigate('/journals/create')} className="mt-3 inline-flex min-h-11 items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 text-xs font-bold text-slate-700 hover:bg-slate-50">
              <BookOpen size={16} aria-hidden="true" /> Input manual di Jurnal Umum
            </button>
          </div>

          <div ref={proposalRef} className="min-w-0 scroll-mt-3">
            <JournalProposalPanel
              snapshot={agent.snapshot}
              status={agent.uiStatus}
              accounts={accounts}
              editingTransactionId={editingTransactionId}
              editDraft={editDraft}
              editValidation={editValidation}
              editSaving={agent.operation === 'editing'}
              onStartEdit={startEdit}
              onEditDraftChange={updateEditDraft}
              onCancelEdit={() => setEditingTransactionId(null)}
              onSaveEdit={() => void saveEdit()}
              onAnswerInConversation={() => conversationRef.current?.scrollIntoView({ behavior: scrollBehavior, block: 'start' })}
              onApprove={() => void agent.approve()}
              onOpenJournals={() => navigate('/journals', { state: { journalIds: agent.snapshot?.savedJournals.map((item) => item.journalId) ?? [] } })}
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
    </main>
  );
}
