import { decimalToMinor, minorToDecimal } from '@/shared/money';
import axios from 'axios';
import { publicApi } from '@/lib/http';
import { USE_MOCK_API } from '@/shared/config';
import { createJournalDraftBatch } from '@/features/journals/api/journal.api';
import { localToday } from '@/features/journals/journal.validation';
import type { AccountOption, DraftJournalInput, JournalDraftPayload } from '@/features/journals/types/journal.types';
import type {
  AgentJournalLine,
  AgentThreadAction,
  AgentThreadSnapshot,
  AgentThreadStatus,
  AgentThreadSummary,
  AgentTransaction,
  AgentTransactionStatus,
  AgentTransactionSummary,
  AssistantMessage,
  CreateAgentThreadRequest,
  AgentModelCatalog,
  AgentThreadPage,
} from '../types/aiAssistant.types';
import type {
  ApiAgentError,
  ApiModelCatalog,
  ApiSnapshot,
  ApiThreadModel,
  ApiThreadPage,
  ApiThreadSummary,
  ApiTransactionSelectionAction,
  ApiValidationIssue,
} from './aiAssistant.contract';

const THREADS_ENDPOINT = '/ai-agent/threads';
const MOCK_STORE_KEY = 'sia-ai-agent-threads-v1';
const ACTIVE_THREAD_KEY = 'sia-ai-agent-active-thread-v1';
// A synchronous graph can make several provider calls (60 seconds per call).
// Let the backend finish instead of inheriting the shared 10-second timeout.
const RUN_TIMEOUT = 0;

interface MockThreadStore {
  version: 1;
  threads: AgentThreadSnapshot[];
}

let memoryStore: MockThreadStore = { version: 1, threads: [] };

const delay = (duration = 500, signal?: AbortSignal) => new Promise<void>((resolve, reject) => {
  const timer = window.setTimeout(resolve, duration);
  signal?.addEventListener('abort', () => {
    window.clearTimeout(timer);
    reject(new DOMException('Permintaan dibatalkan.', 'AbortError'));
  }, { once: true });
});

function readMockStore(): MockThreadStore {
  if (typeof localStorage === 'undefined') return structuredClone(memoryStore);
  const raw = localStorage.getItem(MOCK_STORE_KEY);
  if (!raw) return { version: 1, threads: [] };
  try {
    const parsed = JSON.parse(raw) as MockThreadStore;
    return parsed.version === 1 && Array.isArray(parsed.threads)
      ? parsed
      : { version: 1, threads: [] };
  } catch {
    return { version: 1, threads: [] };
  }
}

function writeMockStore(store: MockThreadStore) {
  memoryStore = structuredClone(store);
  if (typeof localStorage !== 'undefined') {
    localStorage.setItem(MOCK_STORE_KEY, JSON.stringify(store));
  }
}

function issueMessage(issue: ApiValidationIssue): string {
  return issue.line_index == null ? issue.message : `Baris ${issue.line_index}: ${issue.message}`;
}

function mapThreadStatus(status: string): AgentThreadStatus {
  switch (status) {
    case 'PROCESSING':
    case 'NEEDS_CLARIFICATION':
    case 'READY_FOR_REVIEW':
    case 'NEEDS_CORRECTION':
    case 'DRAFT_SAVED':
    case 'CANCELLED':
    case 'FAILED':
      return status;
    default:
      return 'FAILED';
  }
}

function mapTransactionStatus(status: string, saved: boolean): AgentTransactionStatus {
  if (status === 'CANCELLED') return 'CANCELLED';
  if (saved) return 'DRAFT_SAVED';
  if (status === 'VALID') return 'READY_FOR_REVIEW';
  if (status === 'NEEDS_CLARIFICATION') return 'NEEDS_CLARIFICATION';
  return 'NEEDS_CORRECTION';
}

function mapSnapshot(input: ApiSnapshot): AgentThreadSnapshot {
  const savedJournals = input.saved_journals.map((journal) => ({
    transactionId: journal.transaction_id,
    journalId: journal.journal_id,
    journalCode: journal.transaction_code,
  }));
  const savedIds = new Set(savedJournals.map((journal) => journal.transactionId));
  const summary = input.transaction_summary;
  return {
    threadId: input.thread_id,
    title: input.title,
    status: mapThreadStatus(input.status),
    modelKey: input.model_key,
    createdAt: input.created_at,
    domainQuestion: input.domain_question,
    closureReason: input.closure_reason,
    waitingFor: input.waiting_for,
    canRetry: input.can_retry,
    modelUsage: input.model_usage,
    updatedAt: input.updated_at,
    proposalVersion: input.proposal_version,
    messages: input.messages.flatMap((message, index) => message.role === 'system' ? [] : [{
      id: `${input.thread_id}:message:${index}`,
      role: message.role,
      content: message.content,
      createdAt: input.created_at,
    }]),
    transactions: input.transactions.map((transaction) => ({
      transactionId: transaction.transaction_id,
      sequence: transaction.sequence,
      title: transaction.description,
      description: transaction.description,
      transactionDate: transaction.transaction_date ?? '',
      status: mapTransactionStatus(transaction.status, savedIds.has(transaction.transaction_id)),
      sourceStatus: transaction.status,
      candidates: transaction.candidates,
      llmOrigins: transaction.llm_origins,
      lines: transaction.lines.map((line, lineIndex) => ({
        clientId: `${transaction.transaction_id}:line:${lineIndex}`,
        accountCode: line.account_code,
        accountName: line.account_name ?? line.account_code,
        debit: line.debit,
        credit: line.credit,
      })),
      referenceIds: transaction.reference_ids ?? [],
      totalDebit: transaction.total_debit,
      totalCredit: transaction.total_credit,
      validationErrors: [...transaction.issues, ...transaction.edit_issues].map(issueMessage),
      clarification: transaction.questions.length
        ? {
            question: transaction.questions.join('\n'),
            options: [],
          }
        : undefined,
    })).sort((left, right) => left.sequence - right.sequence),
    transactionSummary: {
      total: summary.total,
      active: summary.active,
      cancelled: summary.cancelled,
      valid: summary.valid,
      needsClarification: summary.needs_clarification,
      needsCorrection: summary.needs_correction,
      totalDebit: summary.total_debit,
      totalCredit: summary.total_credit,
      ready: summary.ready,
    },
    affectedTransactionIds: input.affected_transaction_ids ?? [],
    canApprove: input.can_approve,
    savedJournals,
  };
}

function mapSummary(input: ApiThreadSummary): AgentThreadSummary {
  return {
    threadId: input.thread_id,
    title: input.title,
    preview: input.title,
    status: mapThreadStatus(input.status),
    modelKey: input.model_key,
    createdAt: input.created_at,
    proposalVersion: input.proposal_version,
    canApprove: input.can_approve,
    updatedAt: input.updated_at,
  };
}

function decimal(value: number): string {
  return (Math.round(value * 100) / 100).toFixed(2);
}

function numberValue(value: string): number {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

function parseIdr(raw: string): number {
  const cleaned = raw.replace(/\s/g, '');
  const hasDecimalComma = /,\d{1,2}$/.test(cleaned);
  const normalized = hasDecimalComma
    ? cleaned.replace(/\./g, '').replace(',', '.')
    : cleaned.replace(/[.,]/g, '');
  const value = Number(normalized);
  return Number.isFinite(value) ? value : 0;
}

function amountsFrom(message: string): number[] {
  const values: number[] = [];
  const currencyPattern = /rp\s*([\d.]+(?:,\d{1,2})?)/gi;
  for (const match of message.matchAll(currencyPattern)) values.push(parseIdr(match[1]));
  if (values.length) return values;

  const suffixPattern = /(\d+(?:[.,]\d+)?)\s*(miliar|juta|jt|ribu|rb)\b/gi;
  for (const match of message.matchAll(suffixPattern)) {
    const base = Number(match[1].replace(',', '.'));
    const suffix = match[2].toLowerCase();
    const multiplier = suffix === 'miliar' ? 1_000_000_000
      : suffix === 'juta' || suffix === 'jt' ? 1_000_000
        : 1_000;
    values.push(Number.isFinite(base) ? base * multiplier : 0);
  }
  return values;
}

function activeAccount(
  accounts: AccountOption[],
  names: string[],
  group?: AccountOption['group'],
  allowGroupFallback = false,
): AccountOption | undefined {
  const active = accounts.filter((account) => account.status === 'ACTIVE');
  return active.find((account) => names.some((name) => {
    const accountName = account.name.toLowerCase();
    const needle = name.toLowerCase();
    return accountName === needle
      || accountName.startsWith(`${needle} `)
      || accountName.endsWith(` ${needle}`)
      || accountName.includes(` ${needle} `);
  }))
    ?? (allowGroupFallback ? active.find((account) => group ? account.group === group : false) : undefined);
}

function makeLine(
  account: AccountOption | undefined,
  debit: number,
  credit: number,
): AgentJournalLine {
  return {
    clientId: crypto.randomUUID(),
    accountCode: account?.code ?? '',
    accountName: account?.name ?? 'Pilih akun CoA',
    debit: decimal(debit),
    credit: decimal(credit),
  };
}

function transactionTitle(message: string): string {
  const normalized = message.toLowerCase();
  if (/peralatan/.test(normalized)) return 'Pembelian peralatan kantor';
  if (/perlengkapan|atk/.test(normalized)) return 'Pembelian perlengkapan kantor';
  if (/listrik|pln/.test(normalized)) return 'Tagihan listrik';
  if (/internet|wifi|telepon/.test(normalized)) return 'Beban internet';
  if (/pendapatan|jasa|penjualan/.test(normalized)) return 'Pendapatan jasa';
  if (/sewa/.test(normalized)) return 'Beban sewa';
  if (/gaji|upah/.test(normalized)) return 'Beban gaji';
  if (/utang/.test(normalized)) return 'Transaksi utang usaha';
  const compact = message.replace(/^\s*\d+[.)-]?\s*/, '').replace(/\s+/g, ' ').trim();
  return compact.length > 48 ? `${compact.slice(0, 45)}…` : compact;
}

function expenseAccount(message: string, accounts: AccountOption[]) {
  const normalized = message.toLowerCase();
  if (/listrik|pln/.test(normalized)) return activeAccount(accounts, ['listrik'], 'EXPENSE');
  if (/internet|wifi|telepon/.test(normalized)) return activeAccount(accounts, ['internet', 'telepon'], 'EXPENSE');
  if (/sewa/.test(normalized)) return activeAccount(accounts, ['sewa'], 'EXPENSE');
  if (/gaji|upah/.test(normalized)) return activeAccount(accounts, ['gaji', 'upah'], 'EXPENSE');
  return activeAccount(accounts, ['administrasi'], 'EXPENSE', true);
}

function validateTransaction(transaction: AgentTransaction, accounts: AccountOption[]): AgentTransaction {
  const errors: string[] = [];
  if (!transaction.description.trim()) errors.push('Keterangan transaksi wajib diisi.');
  if (!transaction.transactionDate) errors.push('Tanggal transaksi wajib diisi.');
  if (transaction.lines.length < 2) errors.push('Jurnal harus memiliki minimal dua baris.');

  let debit = 0;
  let credit = 0;
  transaction.lines.forEach((line, index) => {
    const lineDebit = numberValue(line.debit);
    const lineCredit = numberValue(line.credit);
    if (!accounts.some((account) => account.code === line.accountCode && account.status === 'ACTIVE')) {
      errors.push(`Akun pada baris ${index + 1} tidak aktif atau belum dipilih.`);
    }
    if ((lineDebit > 0) === (lineCredit > 0)) {
      errors.push(`Baris ${index + 1} harus memiliki tepat satu nilai debit atau kredit.`);
    }
    debit += lineDebit;
    credit += lineCredit;
  });
  if (debit <= 0 || Math.abs(debit - credit) > 0.0001) {
    errors.push('Total debit dan kredit harus sama dan lebih besar dari nol.');
  }

  return {
    ...transaction,
    totalDebit: decimal(debit),
    totalCredit: decimal(credit),
    validationErrors: errors,
    status: errors.length ? 'NEEDS_CORRECTION' : 'READY_FOR_REVIEW',
  };
}

function buildTransaction(
  description: string,
  sequence: number,
  accounts: AccountOption[],
): AgentTransaction {
  const normalized = description.toLowerCase();
  const amounts = amountsFrom(description);
  const total = amounts[0] ?? 0;
  const transactionId = crypto.randomUUID();
  const base: AgentTransaction = {
    transactionId,
    sequence,
    title: transactionTitle(description),
    description: description.trim(),
    transactionDate: localToday(),
    status: 'READY_FOR_REVIEW',
    lines: [],
    totalDebit: '0.00',
    totalCredit: '0.00',
    validationErrors: [],
  };

  const mentionsPayment = /tunai|kas|bank|transfer|rekening|utang|hutang|dibayar|bayar/.test(normalized);
  if (/tagihan|listrik|internet|sewa/.test(normalized) && !mentionsPayment) {
    return {
      ...base,
      status: 'NEEDS_CLARIFICATION',
      clarification: {
        question: `${base.title} dibayar dari kas, via bank, atau masih utang?`,
        options: ['Kas', 'Transfer bank', 'Masih utang'],
      },
    };
  }

  const cash = activeAccount(accounts, ['kas'], 'ASSET');
  const bank = activeAccount(accounts, ['bank', 'bca', 'rekening'], 'ASSET');
  const payable = activeAccount(accounts, ['utang usaha', 'utang'], 'LIABILITY');
  const receivable = activeAccount(accounts, ['piutang'], 'ASSET');
  const revenue = activeAccount(accounts, ['pendapatan jasa', 'pendapatan'], 'REVENUE');
  const paymentAccount = /bank|transfer|rekening|bca/.test(normalized) ? bank : cash;
  let lines: AgentJournalLine[];

  if (/beli|pembelian/.test(normalized) && /peralatan|perlengkapan|kendaraan|inventaris|atk/.test(normalized)) {
    const asset = /peralatan/.test(normalized)
      ? activeAccount(accounts, ['peralatan'], 'ASSET')
      : activeAccount(accounts, ['perlengkapan', 'atk'], 'ASSET');
    const partialCash = amounts[1] ?? 0;
    lines = [makeLine(asset, total, 0)];
    if (/utang|hutang|tempo/.test(normalized) && partialCash > 0 && partialCash < total) {
      lines.push(makeLine(paymentAccount, 0, partialCash));
      lines.push(makeLine(payable, 0, total - partialCash));
    } else {
      lines.push(makeLine(/utang|hutang|tempo/.test(normalized) ? payable : paymentAccount, 0, total));
    }
  } else if (/pendapatan|penjualan|jasa/.test(normalized)) {
    const debitAccount = /piutang|belum dibayar|tempo/.test(normalized) ? receivable : paymentAccount;
    lines = [makeLine(debitAccount, total, 0), makeLine(revenue, 0, total)];
  } else if (/pelunasan|lunas/.test(normalized) && /utang|hutang/.test(normalized)) {
    lines = [makeLine(payable, total, 0), makeLine(paymentAccount, 0, total)];
  } else {
    lines = [
      makeLine(expenseAccount(normalized, accounts), total, 0),
      makeLine(/utang|hutang|tempo/.test(normalized) ? payable : paymentAccount, 0, total),
    ];
  }

  return validateTransaction({ ...base, lines }, accounts);
}

function splitTransactions(message: string): string[] {
  return message
    .split(/\r?\n/)
    .map((line) => line.replace(/^\s*(?:[-*•]|\d+[.)])\s*/, '').trim())
    .filter(Boolean);
}

function threadStatus(transactions: AgentTransaction[]): AgentThreadStatus {
  if (transactions.some((item) => item.status === 'NEEDS_CLARIFICATION')) return 'NEEDS_CLARIFICATION';
  if (transactions.some((item) => item.status === 'NEEDS_CORRECTION')) return 'NEEDS_CORRECTION';
  return transactions.length ? 'READY_FOR_REVIEW' : 'EMPTY';
}

function canApprove(transactions: AgentTransaction[]): boolean {
  return transactions.length > 0 && transactions.every((item) => item.status === 'READY_FOR_REVIEW');
}

function mockTransactionSummary(transactions: AgentTransaction[], ready: boolean): AgentTransactionSummary {
  const active = transactions.filter((item) => item.status !== 'CANCELLED');
  const sum = (key: 'totalDebit' | 'totalCredit') => minorToDecimal(
    active.reduce((total, item) => total + decimalToMinor(item[key] ?? '0'), 0n),
  );
  return {
    total: transactions.length,
    active: active.length,
    cancelled: transactions.length - active.length,
    valid: active.filter((item) => item.status === 'READY_FOR_REVIEW' || item.status === 'DRAFT_SAVED').length,
    needsClarification: active.filter((item) => item.status === 'NEEDS_CLARIFICATION').length,
    needsCorrection: active.filter((item) => item.status === 'NEEDS_CORRECTION').length,
    totalDebit: sum('totalDebit'),
    totalCredit: sum('totalCredit'),
    ready,
  };
}

function summaryFromSnapshot(snapshot: AgentThreadSnapshot): AgentThreadSummary {
  const lastMessage = snapshot.messages.at(-1)?.content ?? '';
  return {
    threadId: snapshot.threadId,
    title: snapshot.title,
    preview: snapshot.status === 'DRAFT_SAVED'
      ? `${snapshot.savedJournals.length} draf tersimpan`
      : lastMessage,
    status: snapshot.status,
    updatedAt: snapshot.updatedAt,
  };
}

function saveSnapshot(snapshot: AgentThreadSnapshot) {
  const store = readMockStore();
  const existingIndex = store.threads.findIndex((thread) => thread.threadId === snapshot.threadId);
  if (existingIndex >= 0) store.threads[existingIndex] = snapshot;
  else store.threads.push(snapshot);
  writeMockStore(store);
}

function mockSnapshot(threadId: string): AgentThreadSnapshot {
  const snapshot = readMockStore().threads.find((thread) => thread.threadId === threadId);
  if (!snapshot) throw new Error('Sesi AI tidak ditemukan.');
  const current = structuredClone(snapshot);
  current.transactionSummary = mockTransactionSummary(current.transactions, current.canApprove);
  current.affectedTransactionIds ??= [];
  current.waitingFor = current.status === 'DRAFT_SAVED' || current.status === 'CANCELLED' ? null : 'human_review';
  return current;
}

function toApiAction(action: AgentThreadAction) {
  if (action.action === 'cancel_transaction' || action.action === 'restore_transaction') {
    return {
      action: action.action,
      proposal_version: action.proposalVersion,
      transaction_ids: action.transactionIds,
    } satisfies ApiTransactionSelectionAction;
  }
  if (action.action === 'clarify') {
    return {
      action: action.action,
      ...(action.transactionId ? { transaction_id: action.transactionId } : {}),
      answer: action.answer,
      proposal_version: action.proposalVersion,
    };
  }
  if (action.action === 'edit') {
    return {
      action: action.action,
      transaction_id: action.transactionId,
      proposal_version: action.proposalVersion,
      changes: {
        description: action.transaction.description,
        transaction_date: action.transaction.transactionDate,
        lines: action.transaction.lines.map((line) => ({
          accountCode: line.accountCode,
          debit: minorToDecimal(decimalToMinor(line.debit || 0)),
          credit: minorToDecimal(decimalToMinor(line.credit || 0)),
        })),
      },
    };
  }
  return {
    action: action.action,
    proposal_version: action.proposalVersion,
  };
}

function draftFromTransaction(transaction: AgentTransaction): JournalDraftPayload {
  return {
    transactionCode: '',
    transactionDate: transaction.transactionDate,
    description: transaction.description,
    lines: transaction.lines.map((line) => ({
      accountCode: line.accountCode,
      debit: numberValue(line.debit),
      credit: numberValue(line.credit),
    })),
  };
}

async function mockCreateThread(
  request: CreateAgentThreadRequest,
  accounts: AccountOption[],
  signal?: AbortSignal,
): Promise<AgentThreadSnapshot> {
  const message = request.message.trim();
  if (!message) throw new Error('Deskripsi transaksi tidak boleh kosong.');
  const descriptions = splitTransactions(message);
  if (!descriptions.length) throw new Error('Tuliskan minimal satu transaksi.');
  await delay(650, signal);

  const now = new Date().toISOString();
  const transactions = descriptions.map((description, index) => buildTransaction(description, index + 1, accounts));
  const readyCount = transactions.filter((item) => item.status === 'READY_FOR_REVIEW').length;
  const clarificationCount = transactions.filter((item) => item.status === 'NEEDS_CLARIFICATION').length;
  const correctionCount = transactions.filter((item) => item.status === 'NEEDS_CORRECTION').length;
  const assistantContent = clarificationCount
    ? `${readyCount} usulan siap ditinjau. ${clarificationCount} transaksi masih memerlukan klarifikasi.`
    : correctionCount
      ? `${readyCount} usulan siap ditinjau. ${correctionCount} transaksi perlu koreksi akun atau nominal.`
      : `${readyCount} usulan siap ditinjau.`;
  const messages: AssistantMessage[] = [
    { id: crypto.randomUUID(), role: 'user', content: message, createdAt: now },
    { id: crypto.randomUUID(), role: 'assistant', content: assistantContent, createdAt: now },
  ];
  const snapshot: AgentThreadSnapshot = {
    threadId: crypto.randomUUID(),
    title: transactions[0]?.title ?? 'Percakapan baru',
    status: threadStatus(transactions),
    updatedAt: now,
    proposalVersion: 1,
    messages,
    transactions,
    transactionSummary: mockTransactionSummary(transactions, canApprove(transactions)),
    affectedTransactionIds: [],
    canApprove: canApprove(transactions),
    waitingFor: 'human_review',
    savedJournals: [],
    modelKey: request.modelKey ?? 'demo',
    canRetry: false,
  };
  saveSnapshot(snapshot);
  return structuredClone(snapshot);
}

async function mockAction(
  threadId: string,
  action: AgentThreadAction,
  accounts: AccountOption[],
  signal?: AbortSignal,
): Promise<AgentThreadSnapshot> {
  await delay(action.action === 'approve' ? 550 : 350, signal);
  const current = mockSnapshot(threadId);
  if (
    action.action === 'approve'
    && current.status === 'DRAFT_SAVED'
    && current.proposalVersion === action.proposalVersion
  ) {
    return current;
  }
  if (current.proposalVersion !== action.proposalVersion) {
    throw new Error('Versi usulan telah berubah. Muat ulang sesi dan tinjau usulan terbaru.');
  }
  const now = new Date().toISOString();

  if (current.status === 'CANCELLED' || current.status === 'DRAFT_SAVED') {
    throw new Error('Sesi ini sudah selesai.');
  }
  current.affectedTransactionIds = [];
  if (action.action === 'cancel') {
    current.status = 'CANCELLED';
    current.canApprove = false;
    current.waitingFor = null;
    current.transactionSummary.ready = false;
    current.updatedAt = now;
    saveSnapshot(current);
    return structuredClone(current);
  }

  if (action.action === 'cancel_transaction' || action.action === 'restore_transaction') {
    const ids = new Set(action.transactionIds);
    const targets = current.transactions.filter((item) => ids.has(item.transactionId));
    if (!ids.size || ids.size > 100 || ids.size !== action.transactionIds.length || targets.length !== ids.size) {
      throw new Error('Pilihan transaksi tidak dapat digunakan.');
    }
    const cancelling = action.action === 'cancel_transaction';
    for (const transaction of targets) {
      if (cancelling === (transaction.status === 'CANCELLED')) continue;
      if (cancelling) transaction.status = 'CANCELLED';
      else if (transaction.clarification && !transaction.lines.length) transaction.status = 'NEEDS_CLARIFICATION';
      else Object.assign(transaction, validateTransaction(transaction, accounts));
      current.affectedTransactionIds.push(transaction.transactionId);
    }
    if (!current.affectedTransactionIds.length) return current;
  }

  if (action.action === 'clarify') {
    const active = current.transactions.filter((item) => item.status !== 'CANCELLED');
    const waiting = active.filter((item) => item.status === 'NEEDS_CLARIFICATION');
    const transaction = action.transactionId
      ? active.find((item) => item.transactionId === action.transactionId)
      : waiting.length === 1 ? waiting[0] : undefined;
    if (!transaction?.clarification) throw new Error('Klarifikasi transaksi tidak ditemukan.');
    const answer = action.answer.trim();
    if (!answer) throw new Error('Jawaban klarifikasi tidak boleh kosong.');
    const normalized = answer.toLowerCase();
    const amount = amountsFrom(transaction.description)[0] ?? 0;
    const expense = expenseAccount(transaction.description, accounts);
    const credit = /bank|transfer|rekening|bca/.test(normalized)
      ? activeAccount(accounts, ['bank', 'bca', 'rekening'], 'ASSET')
      : /utang|hutang|tempo/.test(normalized)
        ? activeAccount(accounts, ['utang usaha', 'utang'], 'LIABILITY')
        : activeAccount(accounts, ['kas'], 'ASSET');
    Object.assign(transaction, validateTransaction({
      ...transaction,
      clarification: { ...transaction.clarification, answer },
      lines: [makeLine(expense, amount, 0), makeLine(credit, 0, amount)],
    }, accounts));
    current.messages.push(
      { id: crypto.randomUUID(), role: 'user', content: answer, transactionId: transaction.transactionId, createdAt: now },
      {
        id: crypto.randomUUID(),
        role: 'assistant',
        content: `Jawaban diterapkan pada Transaksi ${transaction.sequence} · ${transaction.title}.`,
        transactionId: transaction.transactionId,
        createdAt: now,
      },
    );
  }

  if (action.action === 'edit') {
    const index = current.transactions.findIndex((item) => item.transactionId === action.transactionId);
    if (index < 0 || current.transactions[index].status === 'CANCELLED') throw new Error('Transaksi yang diedit tidak ditemukan.');
    const next: AgentTransaction = {
      ...current.transactions[index],
      description: action.transaction.description,
      transactionDate: action.transaction.transactionDate,
      lines: action.transaction.lines.map((line) => {
        const account = accounts.find((item) => item.code === line.accountCode);
        return {
          clientId: line.clientId,
          accountCode: line.accountCode,
          accountName: account?.name ?? 'Akun tidak ditemukan',
          debit: decimal(Number(line.debit) || 0),
          credit: decimal(Number(line.credit) || 0),
        };
      }),
    };
    current.transactions[index] = validateTransaction(next, accounts);
  }

  if (action.action !== 'approve') current.proposalVersion += 1;
  current.updatedAt = now;
  const activeTransactions = current.transactions.filter((item) => item.status !== 'CANCELLED');
  current.status = activeTransactions.length ? threadStatus(activeTransactions) : 'READY_FOR_REVIEW';
  current.canApprove = canApprove(activeTransactions);

  if (action.action === 'approve') {
    if (!current.canApprove) throw new Error('Selesaikan klarifikasi atau koreksi sebelum menyimpan batch.');
    const result = await createJournalDraftBatch({
      journals: activeTransactions.map(draftFromTransaction),
      source: 'AI_AGENT',
      type: 'GENERAL',
      idempotencyKey: action.requestId ?? `${threadId}:${action.proposalVersion}`,
      proposalId: current.threadId,
      proposalVersion: current.proposalVersion,
    });
    current.savedJournals = activeTransactions.map((transaction, index) => ({
      transactionId: transaction.transactionId,
      journalId: result.journalIds[index],
      journalCode: result.transactionCodes[index],
    }));
    current.transactions = current.transactions.map((transaction) => transaction.status === 'CANCELLED'
      ? transaction : { ...transaction, status: 'DRAFT_SAVED' });
    current.status = 'DRAFT_SAVED';
    current.canApprove = false;
    current.waitingFor = null;
    current.messages.push({
      id: crypto.randomUUID(),
      role: 'assistant',
      content: `${current.savedJournals.length} draf tersimpan dan siap diperiksa di Jurnal Umum.`,
      createdAt: now,
    });
  }

  current.transactionSummary = mockTransactionSummary(current.transactions, current.canApprove);
  saveSnapshot(current);
  return structuredClone(current);
}

export function getStoredActiveThreadId(): string | null {
  return !USE_MOCK_API || typeof sessionStorage === 'undefined' ? null : sessionStorage.getItem(ACTIVE_THREAD_KEY);
}

export function storeActiveThreadId(threadId: string | null) {
  if (!USE_MOCK_API || typeof sessionStorage === 'undefined') return;
  if (threadId) sessionStorage.setItem(ACTIVE_THREAD_KEY, threadId);
  else sessionStorage.removeItem(ACTIVE_THREAD_KEY);
}

export async function listAgentThreads(
  signal?: AbortSignal,
  page = 1,
  pageSize = 10,
): Promise<AgentThreadPage> {
  if (!USE_MOCK_API) {
    const response = await publicApi.get<ApiThreadPage>(
      THREADS_ENDPOINT,
      { signal, params: { page, page_size: pageSize } },
    );
    return {
      items: response.data.items.map(mapSummary),
      page: response.data.page,
      pageSize: response.data.page_size,
      total: response.data.total,
    };
  }
  await delay(120, signal);
  const items = readMockStore().threads
    .map(summaryFromSnapshot)
    .toSorted((a, b) => b.updatedAt.localeCompare(a.updatedAt));
  return { items: items.slice((page - 1) * pageSize, page * pageSize), page, pageSize, total: items.length };
}

export async function getAgentThread(
  threadId: string,
  signal?: AbortSignal,
): Promise<AgentThreadSnapshot> {
  if (!USE_MOCK_API) {
    const response = await publicApi.get<ApiSnapshot>(threadEndpoint(threadId), { signal });
    return mapSnapshot(response.data);
  }
  await delay(160, signal);
  return mockSnapshot(threadId);
}

export async function createAgentThread(
  request: CreateAgentThreadRequest,
  accounts: AccountOption[],
  signal?: AbortSignal,
): Promise<AgentThreadSnapshot> {
  if (!USE_MOCK_API) {
    const response = await publicApi.post<ApiSnapshot>(THREADS_ENDPOINT, {
      message: request.message,
      ...(request.modelKey ? { model_key: request.modelKey } : {}),
    }, { signal, timeout: RUN_TIMEOUT });
    return mapSnapshot(response.data);
  }
  return mockCreateThread(request, accounts, signal);
}

export async function actOnAgentThread(
  threadId: string,
  action: AgentThreadAction,
  accounts: AccountOption[],
  signal?: AbortSignal,
): Promise<AgentThreadSnapshot> {
  if (!USE_MOCK_API) {
    const response = await publicApi.post<ApiSnapshot>(
      `${threadEndpoint(threadId)}/actions`,
      toApiAction(action),
      { signal, timeout: RUN_TIMEOUT },
    );
    return mapSnapshot(response.data);
  }
  return mockAction(threadId, action, accounts, signal);
}

function threadEndpoint(threadId: string): string {
  return `${THREADS_ENDPOINT}/${encodeURIComponent(threadId)}`;
}

export async function listAgentModels(signal?: AbortSignal): Promise<AgentModelCatalog> {
  if (USE_MOCK_API) {
    return { items: [{ modelKey: 'demo', label: 'Demo lokal', kind: 'single' }], defaultModelKey: 'demo' };
  }
  const { data } = await publicApi.get<ApiModelCatalog>('/ai-agent/models', { signal });
  return {
    items: data.items.map((item) => ({ modelKey: item.model_key, label: item.label, kind: item.kind })),
    defaultModelKey: data.default_model_key,
  };
}

export async function updateAgentThreadModel(threadId: string, modelKey: string, signal?: AbortSignal) {
  if (USE_MOCK_API) {
    const current = mockSnapshot(threadId);
    if (current.status === 'DRAFT_SAVED' || current.status === 'CANCELLED') throw new Error('Sesi ini sudah selesai.');
    current.modelKey = modelKey;
    current.updatedAt = new Date().toISOString();
    saveSnapshot(current);
    return { threadId, modelKey, updatedAt: current.updatedAt };
  }
  const { data } = await publicApi.patch<ApiThreadModel>(`${threadEndpoint(threadId)}/model`, {
    model_key: modelKey,
  }, { signal });
  return { threadId: data.thread_id, modelKey: data.model_key, updatedAt: data.updated_at };
}

export async function retryAgentThread(threadId: string, signal?: AbortSignal): Promise<AgentThreadSnapshot> {
  if (USE_MOCK_API) throw new Error('Tidak ada proses gagal yang dapat dicoba ulang pada mode demo.');
  // The backend resumes its checkpoint. Replaying a user action would duplicate input.
  const { data } = await publicApi.post<ApiSnapshot>(`${threadEndpoint(threadId)}/actions`, undefined, {
    params: { retry: true }, signal, timeout: RUN_TIMEOUT,
  });
  return mapSnapshot(data);
}

export function getAgentErrorContext(error: unknown) {
  if (!axios.isAxiosError<ApiAgentError>(error)) return null;
  const data = error.response?.data;
  return {
    status: error.response?.status,
    code: data?.code,
    threadId: data?.thread_id,
    issues: data?.issues ?? [],
    snapshot: data?.snapshot ? mapSnapshot(data.snapshot) : null,
  };
}

export function toEditorTransaction(transaction: AgentTransaction): DraftJournalInput {
  return {
    clientId: transaction.transactionId,
    transactionCode: '',
    transactionDate: transaction.transactionDate,
    description: transaction.description,
    lines: transaction.lines.map((line) => ({
      clientId: line.clientId,
      accountCode: line.accountCode,
      debit: decimalToMinor(line.debit) ? line.debit : '',
      credit: decimalToMinor(line.credit) ? line.credit : '',
    })),
  };
}
