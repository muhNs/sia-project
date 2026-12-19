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
  AgentTransactionSelectionAction,
} from '../types/aiAssistant.types';

type PendingOperation = 'loading' | 'processing' | 'clarifying' | 'editing' | 'saving' | 'cancelling'
  | 'cancel_transaction' | 'restore_transaction' | 'model' | 'retrying' | null;

const WAITING_FOR_ACTION = new Set(['input_domain_guard', 'parse_and_clarify', 'human_review']);

function transactionChange(before: AgentThreadSnapshot, after: AgentThreadSnapshot) {
  if (before.threadId !== after.threadId || before.proposalVersion === after.proposalVersion) return null;
  const affected = new Set(after.affectedTransactionIds);
  const previous = new Map(before.transactions.map((item) => [item.transactionId, item.status]));
  const changed = after.transactions.filter((item) => affected.has(item.transactionId));
  const cancelled = changed.filter((item) => item.status === 'CANCELLED' && previous.get(item.transactionId) !== 'CANCELLED');
  const restored = changed.filter((item) => item.status !== 'CANCELLED' && previous.get(item.transactionId) === 'CANCELLED');
  const describe = (items: typeof changed, verb: string) =>
    items.length ? `Transaksi ${items.map((item) => item.sequence).join(', ')} ${verb}.` : '';
  return {
    ids: changed.map((item) => item.transactionId),
    notice: [describe(cancelled, 'dibatalkan'), describe(restored, 'dipulihkan')].filter(Boolean).join(' '),
  };
}

function messageFrom(error: unknown): string {
  return error instanceof Error && error.message
    ? error.message : 'Permintaan AI Agent tidak dapat diselesaikan.';
}

export function useAgentThread(accounts: AccountOption[], initialThreadId?: string) {
  const [snapshot, setSnapshot] = useState<AgentThreadSnapshot | null>(null);
  const [history, setHistory] = useState<AgentThreadSummary[]>([]);
  const [historyPage, setHistoryPage] = useState(0);
  const [historyTotal, setHistoryTotal] = useState(0);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [modelCatalog, setModelCatalog] = useState<AgentModelCatalog>({ items: [], defaultModelKey: null });
  const [modelOverride, setModelOverride] = useState<string | null>(null);
  const selectedModelKey = modelOverride ?? modelCatalog.defaultModelKey ?? '';
  const [operation, setOperation] = useState<PendingOperation>('loading');
  const [error, setError] = useState('');
  const [pendingMessage, setPendingMessage] = useState('');
  const [unknownCreate, setUnknownCreate] = useState(false);
  const [reloadThreadId, setReloadThreadId] = useState<string | null>(null);
  const [change, setChange] = useState<ReturnType<typeof transactionChange>>(null);
  const requestSequence = useRef(0);
  const abortRef = useRef<AbortController | null>(null);
  const historyAbortRef = useRef<AbortController | null>(null);
  const busyRef = useRef(true);
  const canAct = Boolean(snapshot && !reloadThreadId && !snapshot.canRetry
    && WAITING_FOR_ACTION.has(snapshot.waitingFor ?? '')
    && ['READY_FOR_REVIEW', 'NEEDS_CLARIFICATION', 'NEEDS_CORRECTION'].includes(snapshot.status));
  const canEdit = canAct && snapshot?.waitingFor === 'human_review';

  useEffect(() => {
    const controller = new AbortController();
    abortRef.current = controller;
    const sequence = ++requestSequence.current;
    const activeThreadId = initialThreadId ?? getStoredActiveThreadId();
    busyRef.current = true;
    queueMicrotask(() => {
      if (controller.signal.aborted || sequence !== requestSequence.current) return;
      setSnapshot(null);
      setOperation('loading');
      setChange(null);
      setReloadThreadId(null);
      setError('');
      setPendingMessage('');
    });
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
      } else if (activeThreadId) {
        setReloadThreadId(activeThreadId);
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
  }, [initialThreadId]);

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
    setChange(null);
    return { controller, sequence };
  }

  function isCurrent(controller: AbortController, sequence: number) {
    return !controller.signal.aborted && sequence === requestSequence.current;
  }

  function applySnapshot(next: AgentThreadSnapshot) {
    setSnapshot(next);
    setReloadThreadId(null);
    setUnknownCreate(false);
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

  async function recover(
    errorValue: unknown, threadId: string | undefined, controller: AbortController, sequence: number, reading = false,
  ) {
    const context = getAgentErrorContext(errorValue);
    const recoveryId = threadId ?? context?.threadId;
    const status = context?.status;
    const code = context?.code;
    const lostAccess = status === 401 || status === 403 || (status === 404 && code !== 'transaction_not_found');
    const uncertain = !status || status >= 500 || status === 408;
    const mustRefresh = status === 409 || code === 'transaction_not_found' || uncertain;
    let needsReload = false;
    if (lostAccess) {
      setSnapshot(null);
      setReloadThreadId(null);
      storeActiveThreadId(null);
    } else if (recoveryId && mustRefresh && !reading) {
      needsReload = true;
      try {
        const latest = await getAgentThread(recoveryId, controller.signal);
        if (!isCurrent(controller, sequence)) return;
        applySnapshot(latest);
        needsReload = false;
      } catch (refreshError) {
        if (!isCurrent(controller, sequence)) return;
        const refreshStatus = getAgentErrorContext(refreshError)?.status;
        if (refreshStatus && [401, 403, 404].includes(refreshStatus)) {
          setSnapshot(null);
          setReloadThreadId(null);
          storeActiveThreadId(null);
          setError(messageFrom(refreshError));
          setPendingMessage('');
          return;
        }
      }
    } else if (context?.snapshot && !reading) {
      applySnapshot(context.snapshot);
    } else if (reading && recoveryId && uncertain) {
      needsReload = true;
    }
    if (!isCurrent(controller, sequence)) return;
    if (needsReload && recoveryId) setReloadThreadId(recoveryId);
    const unknownOutcome = !recoveryId && uncertain;
    if (unknownOutcome) setUnknownCreate(true);
    if (!reading && !lostAccess && (recoveryId || unknownOutcome)) await refreshHistory(controller, sequence);
    if (!isCurrent(controller, sequence)) return;
    setPendingMessage('');
    const detail = [messageFrom(errorValue), ...(context?.issues ?? []).map(issue => issue.message)].join(' · ');
    if (needsReload) setError('Snapshot terbaru belum dapat dimuat. Muat ulang sesi sebelum meneruskan.');
    else if (unknownOutcome) setError('Hasil permintaan belum diketahui. Periksa riwayat sebelum memilih Chat Baru.');
    else if (code === 'stale_version' || code === 'session_conflict') {
      setError('Usulan telah berubah. Tinjau versi terbaru dan konfirmasi kembali tindakan Anda.');
    } else if (code === 'transaction_not_found') setError('Pilihan sudah berubah. Pilih kembali transaksi dari versi terbaru.');
    else if (code === 'transaction_cancelled') setError('Transaksi dibatalkan. Pulihkan transaksi untuk melanjutkan revisi.');
    else if (uncertain && !reading && !lostAccess) {
      setError('Hasil permintaan sempat tidak diketahui. Periksa status terbaru sebelum meneruskan.');
    } else setError(detail);
  }

  async function run(
    operationName: Exclude<PendingOperation, null>,
    request: (signal: AbortSignal) => Promise<AgentThreadSnapshot>,
    threadId?: string,
  ) {
    const reading = operationName === 'loading';
    if (busyRef.current && !reading) return null;
    const { controller, sequence } = begin(operationName);
    try {
      const next = await request(controller.signal);
      if (!isCurrent(controller, sequence)) return null;
      applySnapshot(next);
      if (!reading && snapshot) setChange(transactionChange(snapshot, next));
      await refreshHistory(controller, sequence);
      return isCurrent(controller, sequence) ? next : null;
    } catch (requestError) {
      if (!axios.isCancel(requestError) && isCurrent(controller, sequence)) {
        await recover(requestError, threadId, controller, sequence, reading);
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
    if (!cleanMessage || busyRef.current || snapshot || unknownCreate || !selectedModelKey) return Promise.resolve(null);
    setPendingMessage(cleanMessage);
    return run('processing', (signal) => createAgentThread({
      message: cleanMessage, modelKey: selectedModelKey || undefined,
    }, accounts, signal));
  }

  function selectThread(threadId: string) {
    if (snapshot?.threadId === threadId && !reloadThreadId) return Promise.resolve(null);
    setSnapshot(null);
    setReloadThreadId(null);
    setPendingMessage('');
    setUnknownCreate(false);
    storeActiveThreadId(null);
    return run('loading', (signal) => getAgentThread(threadId, signal), threadId);
  }

  function reloadThread() {
    if (!reloadThreadId || busyRef.current) return Promise.resolve(null);
    return run('loading', (signal) => getAgentThread(reloadThreadId, signal), reloadThreadId);
  }

  function newThread() {
    if (busyRef.current) return;
    setSnapshot(null);
    setReloadThreadId(null);
    setChange(null);
    setUnknownCreate(false);
    setModelOverride(null);
    setPendingMessage('');
    setError('');
    storeActiveThreadId(null);
  }

  function runAction(operationName: Exclude<PendingOperation, null>, action: AgentThreadAction) {
    if (!snapshot || !canAct) return Promise.resolve(null);
    return run(operationName, (signal) => actOnAgentThread(snapshot.threadId, action, accounts, signal), snapshot.threadId);
  }

  function clarify(transactionId: string | undefined, answer: string) {
    if (!snapshot || !canAct || !answer.trim() || busyRef.current) return Promise.resolve(null);
    if (transactionId && !snapshot.transactions.some((item) =>
      item.transactionId === transactionId && item.status !== 'CANCELLED')) return Promise.resolve(null);
    setPendingMessage(answer.trim());
    return runAction('clarifying', {
      action: 'clarify', transactionId, answer: answer.trim(), proposalVersion: snapshot.proposalVersion,
    });
  }

  function saveEdit(transactionId: string, transaction: DraftJournalInput) {
    if (!snapshot || !canEdit || !snapshot.transactions.some((item) =>
      item.transactionId === transactionId && item.status !== 'CANCELLED')) return Promise.resolve(null);
    return runAction('editing', { action: 'edit', transactionId, transaction, proposalVersion: snapshot.proposalVersion });
  }

  function approve() {
    if (!snapshot?.canApprove || snapshot.transactionSummary.active === 0) return Promise.resolve(null);
    return runAction('saving', { action: 'approve', proposalVersion: snapshot.proposalVersion });
  }

  function cancel() {
    if (!snapshot) return Promise.resolve(null);
    return runAction('cancelling', { action: 'cancel', proposalVersion: snapshot.proposalVersion });
  }

  function changeTransactions(threadId: string, action: AgentTransactionSelectionAction) {
    if (!snapshot || !canAct || snapshot.threadId !== threadId || busyRef.current) return Promise.resolve(null);
    if (snapshot.proposalVersion !== action.proposalVersion) {
      setError('Versi usulan telah berubah. Pilih transaksi dan konfirmasi kembali tindakan Anda.');
      return Promise.resolve(null);
    }
    const ids = new Set(action.transactionIds);
    const restoring = action.action === 'restore_transaction';
    const eligible = snapshot.transactions.filter((item) => (item.status === 'CANCELLED') === restoring);
    if (!ids.size || ids.size > 100 || ids.size !== action.transactionIds.length
      || eligible.filter((item) => ids.has(item.transactionId)).length !== ids.size) {
      setError('Pilihan sudah berubah. Pilih kembali transaksi dari versi terbaru.');
      return Promise.resolve(null);
    }
    return runAction(action.action, action);
  }

  function retry() {
    if (!snapshot?.canRetry || reloadThreadId) return Promise.resolve(null);
    return run('retrying', (signal) => retryAgentThread(snapshot.threadId, signal), snapshot.threadId);
  }

  async function changeModel(modelKey: string) {
    if (busyRef.current || reloadThreadId || snapshot?.status === 'CANCELLED' || snapshot?.status === 'DRAFT_SAVED') return;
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
    operation, uiStatus, error, pendingMessage, unknownCreate, sendMessage, selectThread,
    newThread, clarify, saveEdit, approve, cancel, changeTransactions, retry, changeModel, loadMoreHistory,
    canAct, canEdit, reloadThreadId, reloadThread, change,
    clearError: () => setError(''),
  };
}
