import axios from 'axios';
import { useEffect, useRef, useState } from 'react';
import type { AccountOption, DraftJournalInput } from '@/features/journals/types/journal.types';
import {
  actOnAgentThread, createAgentThread, getAgentErrorContext, getAgentThread,
  getStoredActiveThreadId, listAgentModels, listAgentThreads, retryAgentThread,
  storeActiveThreadId, updateAgentThreadModel,
} from '../api/aiAssistant.api';
import type {
  AgentModelCatalog, AgentThreadAction, AgentThreadSnapshot, AgentThreadStatus, AgentThreadSummary,
} from '../types/aiAssistant.types';

type PendingOperation = 'loading' | 'processing' | 'clarifying' | 'editing' | 'saving' | 'cancelling' | 'model' | 'retrying' | null;

function messageFrom(error: unknown): string {
  return error instanceof Error && error.message
    ? error.message : 'Permintaan AI Agent tidak dapat diselesaikan.';
}

export function useAgentThread(accounts: AccountOption[]) {
  const [snapshot, setSnapshot] = useState<AgentThreadSnapshot | null>(null);
  const [history, setHistory] = useState<AgentThreadSummary[]>([]);
  const [historyPage, setHistoryPage] = useState(0);
  const [historyTotal, setHistoryTotal] = useState(0);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [modelCatalog, setModelCatalog] = useState<AgentModelCatalog>({ items: [], defaultModelKey: null });
  const [modelOverride, setModelOverride] = useState<string | null>(null);
  const selectedModelKey = modelOverride ?? modelCatalog.defaultModelKey ?? modelCatalog.items[0]?.modelKey ?? '';
  const [operation, setOperation] = useState<PendingOperation>('loading');
  const [error, setError] = useState('');
  const [pendingMessage, setPendingMessage] = useState('');
  const requestSequence = useRef(0);
  const abortRef = useRef<AbortController | null>(null);
  const historyAbortRef = useRef<AbortController | null>(null);
  const busyRef = useRef(true);

  useEffect(() => {
    const controller = new AbortController();
    abortRef.current = controller;
    const sequence = ++requestSequence.current;
    const activeThreadId = getStoredActiveThreadId();
    void Promise.allSettled([
      listAgentThreads(controller.signal), listAgentModels(controller.signal),
      activeThreadId ? getAgentThread(activeThreadId, controller.signal) : Promise.resolve(null),
    ]).then(([threads, catalog, active]) => {
      if (controller.signal.aborted || sequence !== requestSequence.current) return;
      if (threads.status === 'fulfilled') {
        setHistory(threads.value.items);
        setHistoryPage(threads.value.page);
        setHistoryTotal(threads.value.total);
      }
      if (catalog.status === 'fulfilled') {
        setModelCatalog(catalog.value);
      }
      if (active.status === 'fulfilled') {
        setSnapshot(active.value);
        if (active.value?.modelKey) setModelOverride(active.value.modelKey);
      } else if ([401, 403, 404, 422].includes(getAgentErrorContext(active.reason)?.status ?? 0)) {
        storeActiveThreadId(null);
      }
      const failure = [threads, catalog, active].find((result) => result.status === 'rejected');
      if (failure?.status === 'rejected') setError(messageFrom(failure.reason));
      busyRef.current = false;
      setOperation(null);
    });
    return () => {
      controller.abort();
      abortRef.current?.abort();
      historyAbortRef.current?.abort();
    };
  }, []);

  function begin(operationName: Exclude<PendingOperation, null>) {
    abortRef.current?.abort();
    historyAbortRef.current?.abort();
    setHistoryLoading(false);
    const controller = new AbortController();
    abortRef.current = controller;
    const sequence = ++requestSequence.current;
    busyRef.current = true;
    setOperation(operationName);
    setError('');
    return { controller, sequence };
  }

  function isCurrent(controller: AbortController, sequence: number) {
    return !controller.signal.aborted && sequence === requestSequence.current;
  }

  function applySnapshot(next: AgentThreadSnapshot) {
    setSnapshot(next);
    setPendingMessage('');
    if (next.modelKey) setModelOverride(next.modelKey);
    storeActiveThreadId(next.threadId);
  }

  async function refreshHistory(controller: AbortController, sequence: number) {
    try {
      const page = await listAgentThreads(controller.signal);
      if (!isCurrent(controller, sequence)) return;
      setHistory(page.items);
      setHistoryPage(page.page);
      setHistoryTotal(page.total);
    } catch (historyError) {
      if (isCurrent(controller, sequence)) {
        setError(`Sesi sudah diperbarui, tetapi riwayat gagal dimuat: ${messageFrom(historyError)}`);
      }
    }
  }

  async function recover(errorValue: unknown, threadId: string | undefined, controller: AbortController, sequence: number) {
    const context = getAgentErrorContext(errorValue);
    const recoveryId = context?.threadId ?? threadId;
    if (context?.snapshot) {
      applySnapshot(context.snapshot);
    } else if (recoveryId && ![401, 403, 404].includes(context?.status ?? 0)) {
      // Creation can fail after MySQL has committed a recoverable thread.
      storeActiveThreadId(recoveryId);
      try {
        const latest = await getAgentThread(recoveryId, controller.signal);
        if (isCurrent(controller, sequence)) applySnapshot(latest);
      } catch {
        // Preserve the last snapshot and original error if recovery also fails.
      }
    }
    if (!isCurrent(controller, sequence)) return;
    if (recoveryId) await refreshHistory(controller, sequence);
    if (!isCurrent(controller, sequence)) return;
    setPendingMessage('');
    setError(messageFrom(errorValue));
  }

  async function run(
    operationName: Exclude<PendingOperation, null>,
    request: (signal: AbortSignal) => Promise<AgentThreadSnapshot>,
    threadId?: string,
  ) {
    if (busyRef.current) return null;
    const { controller, sequence } = begin(operationName);
    try {
      const next = await request(controller.signal);
      if (!isCurrent(controller, sequence)) return null;
      applySnapshot(next);
      await refreshHistory(controller, sequence);
      return isCurrent(controller, sequence) ? next : null;
    } catch (requestError) {
      if (!axios.isCancel(requestError) && isCurrent(controller, sequence)) {
        await recover(requestError, threadId, controller, sequence);
      }
      return null;
    } finally {
      if (isCurrent(controller, sequence)) {
        busyRef.current = false;
        setOperation(null);
      }
    }
  }

  function sendMessage(message: string) {
    const cleanMessage = message.trim();
    if (!cleanMessage || busyRef.current) return Promise.resolve(null);
    setPendingMessage(cleanMessage);
    return run('processing', (signal) => createAgentThread({
      message: cleanMessage, modelKey: selectedModelKey || undefined,
    }, accounts, signal));
  }

  function selectThread(threadId: string) {
    if (snapshot?.threadId === threadId || busyRef.current) return Promise.resolve(null);
    setPendingMessage('');
    return run('loading', (signal) => getAgentThread(threadId, signal));
  }

  function newThread() {
    if (busyRef.current) return;
    setSnapshot(null);
    setModelOverride(null);
    setPendingMessage('');
    setError('');
    storeActiveThreadId(null);
  }

  function runAction(operationName: Exclude<PendingOperation, null>, action: AgentThreadAction) {
    if (!snapshot) return Promise.resolve(null);
    return run(operationName, (signal) => actOnAgentThread(snapshot.threadId, action, accounts, signal), snapshot.threadId);
  }

  function clarify(transactionId: string | undefined, answer: string) {
    if (!snapshot || !answer.trim()) return Promise.resolve(null);
    return runAction('clarifying', {
      action: 'clarify', transactionId, answer: answer.trim(), proposalVersion: snapshot.proposalVersion,
    });
  }

  function saveEdit(transactionId: string, transaction: DraftJournalInput) {
    if (!snapshot) return Promise.resolve(null);
    return runAction('editing', { action: 'edit', transactionId, transaction, proposalVersion: snapshot.proposalVersion });
  }

  function approve() {
    if (!snapshot?.canApprove) return Promise.resolve(null);
    return runAction('saving', { action: 'approve', proposalVersion: snapshot.proposalVersion });
  }

  function cancel() {
    if (!snapshot) return Promise.resolve(null);
    return runAction('cancelling', { action: 'cancel', proposalVersion: snapshot.proposalVersion });
  }

  function retry() {
    if (!snapshot?.canRetry) return Promise.resolve(null);
    return run('retrying', (signal) => retryAgentThread(snapshot.threadId, signal), snapshot.threadId);
  }

  async function changeModel(modelKey: string) {
    if (busyRef.current) return;
    if (!snapshot) {
      setModelOverride(modelKey);
      return;
    }
    const { controller, sequence } = begin('model');
    try {
      const result = await updateAgentThreadModel(snapshot.threadId, modelKey, controller.signal);
      if (!isCurrent(controller, sequence)) return;
      applySnapshot({ ...snapshot, modelKey: result.modelKey, updatedAt: result.updatedAt });
      await refreshHistory(controller, sequence);
    } catch (modelError) {
      if (!axios.isCancel(modelError) && isCurrent(controller, sequence)) {
        await recover(modelError, snapshot.threadId, controller, sequence);
      }
    } finally {
      if (isCurrent(controller, sequence)) {
        busyRef.current = false;
        setOperation(null);
      }
    }
  }

  async function loadMoreHistory() {
    if (busyRef.current || historyLoading || history.length >= historyTotal) return;
    const controller = new AbortController();
    historyAbortRef.current?.abort();
    historyAbortRef.current = controller;
    setHistoryLoading(true);
    try {
      const next = await listAgentThreads(controller.signal, historyPage + 1);
      if (controller.signal.aborted) return;
      setHistory((current) => [...current, ...next.items.filter((item) => !current.some((existing) => existing.threadId === item.threadId))]);
      setHistoryPage(next.page);
      setHistoryTotal(next.total);
    } catch (historyError) {
      if (!controller.signal.aborted) setError(messageFrom(historyError));
    } finally {
      if (!controller.signal.aborted) setHistoryLoading(false);
    }
  }

  const uiStatus: AgentThreadStatus = operation === 'saving' ? 'SAVING'
    : operation === 'editing' ? 'EDITING' : operation ? 'PROCESSING'
      : snapshot?.canRetry ? 'FAILED' : snapshot?.status ?? 'EMPTY';

  return {
    snapshot, history, historyTotal, historyLoading, models: modelCatalog.items, selectedModelKey,
    operation, uiStatus, error, pendingMessage, sendMessage, selectThread,
    newThread, clarify, saveEdit, approve, cancel, retry, changeModel, loadMoreHistory,
    clearError: () => setError(''),
  };
}
