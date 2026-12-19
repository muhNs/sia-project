import { postJournal } from '@/features/journals/api/journal.api';
import type { Journal } from '@/features/journals/types/journal.types';
import { publicApi } from '@/lib/http';
import { USE_MOCK_API } from '@/shared/config';
import { readStore } from '@/shared/mock/store';
import type {
  OpeningBalance,
  OpeningBalanceAccount,
  OpeningBalanceDraftPayload,
  OpeningBalanceSavedDraft,
} from '../types/openingBalance.types';

const OPENING_BALANCE_ENDPOINT = '/opening-balance';
const ACCOUNT_OPTIONS_ENDPOINT = '/coa/options';
const STORAGE_KEY = 'ai-accounting-opening-balance';

interface AccountOptionApiResponse {
  accountCode: string;
  accountName: string;
  category: OpeningBalanceAccount['group'];
  normalBalance: OpeningBalanceAccount['normalBalance'];
  status: OpeningBalanceAccount['status'];
}

function delay(ms = 250) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function decimalFromNumber(value: number): string {
  return value.toFixed(2);
}

function decimalToMinor(value: string): bigint {
  const [whole = '0', fraction = ''] = value.split('.');
  return BigInt(whole) * 100n + BigInt(fraction.padEnd(2, '0'));
}

function minorToDecimal(value: bigint): string {
  return `${value / 100n}.${String(value % 100n).padStart(2, '0')}`;
}

function totalFor(payload: OpeningBalanceDraftPayload, side: 'debit' | 'credit'): string {
  return minorToDecimal(payload.lines.reduce((total, line) => total + decimalToMinor(line[side]), 0n));
}

function readMockOpeningBalance(): OpeningBalance | null {
  const value = localStorage.getItem(STORAGE_KEY);
  if (!value) return null;
  return JSON.parse(value) as OpeningBalance;
}

function writeMockOpeningBalance(value: OpeningBalance): void {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(value));
}

function mockFromPayload(
  payload: OpeningBalanceDraftPayload,
  previous?: OpeningBalance,
): OpeningBalanceSavedDraft {
  const journalId = previous?.journalId ?? Date.now();
  const accounts = readStore().accounts;
  return {
    journalId,
    transactionCode: previous?.transactionCode ?? `OPEN-${String(journalId)}`,
    type: 'OPENING',
    status: 'DRAFT',
    openingDate: payload.openingDate,
    description: payload.description,
    totalDebit: totalFor(payload, 'debit'),
    totalCredit: totalFor(payload, 'credit'),
    lines: payload.lines.map((line, index) => ({
      lineNo: index + 1,
      ...line,
      accountName: accounts.find((account) => account.code === line.accountCode)?.name ?? 'Akun',
    })),
  };
}

function fromJournal(journal: Journal): OpeningBalance {
  return {
    journalId: journal.id,
    transactionCode: journal.transactionCode,
    type: 'OPENING',
    status: journal.status,
    openingDate: journal.transactionDate,
    description: journal.description,
    totalDebit: decimalFromNumber(journal.lines.reduce((total, line) => total + Number(line.debit), 0)),
    totalCredit: decimalFromNumber(journal.lines.reduce((total, line) => total + Number(line.credit), 0)),
    lines: journal.lines.map((line, index) => ({
      lineNo: index + 1,
      accountCode: line.accountCode,
      accountName: line.accountName,
      debit: decimalFromNumber(Number(line.debit)),
      credit: decimalFromNumber(Number(line.credit)),
    })),
  };
}

export async function getOpeningBalanceAccounts(signal?: AbortSignal): Promise<OpeningBalanceAccount[]> {
  if (USE_MOCK_API) {
    await delay();
    signal?.throwIfAborted();
    return readStore().accounts
      .filter((account) => account.status === 'ACTIVE' && ['ASSET', 'LIABILITY', 'EQUITY'].includes(account.group))
      .map((account) => ({
        id: String(account.id),
        code: account.code,
        name: account.name,
        group: account.group,
        normalBalance: account.normalBalance,
        status: 'ACTIVE' as const,
      }))
      .toSorted((a, b) => a.code.localeCompare(b.code));
  }

  const response = await publicApi.get<AccountOptionApiResponse[]>(ACCOUNT_OPTIONS_ENDPOINT, {
    params: { status: 'ACTIVE' },
    signal,
  });
  return response.data
    .filter((account) => ['ASSET', 'LIABILITY', 'EQUITY'].includes(account.category))
    .map((account) => ({
      id: account.accountCode,
      code: account.accountCode,
      name: account.accountName,
      group: account.category,
      normalBalance: account.normalBalance,
      status: account.status,
    }))
    .toSorted((a, b) => a.code.localeCompare(b.code));
}

export async function getOpeningBalance(signal?: AbortSignal, branchId?: number): Promise<OpeningBalance | null> {
  if (USE_MOCK_API) {
    await delay();
    signal?.throwIfAborted();
    return readMockOpeningBalance();
  }

  const response = await publicApi.get<OpeningBalance | null>(OPENING_BALANCE_ENDPOINT, { signal, params: { branchId } });
  return response.data;
}

export async function createOpeningBalance(
  payload: OpeningBalanceDraftPayload,
): Promise<OpeningBalanceSavedDraft> {
  if (USE_MOCK_API) {
    await delay(400);
    if (readMockOpeningBalance()) throw new Error('Saldo awal sudah dibuat. Muat ulang data terbaru.');
    const created = mockFromPayload(payload);
    writeMockOpeningBalance(created);
    return created;
  }

  const response = await publicApi.post<OpeningBalanceSavedDraft>(OPENING_BALANCE_ENDPOINT, payload);
  return response.data;
}

export async function updateOpeningBalance(
  journalId: number,
  payload: OpeningBalanceDraftPayload,
): Promise<OpeningBalanceSavedDraft> {
  if (USE_MOCK_API) {
    await delay(400);
    const current = readMockOpeningBalance();
    if (!current || current.journalId !== journalId) throw new Error('Saldo awal tidak ditemukan.');
    if (current.status !== 'DRAFT') throw new Error('Saldo awal yang sudah diposting tidak dapat diubah.');
    const updated = mockFromPayload(payload, current);
    writeMockOpeningBalance(updated);
    return updated;
  }

  const response = await publicApi.put<OpeningBalanceSavedDraft>(
    `${OPENING_BALANCE_ENDPOINT}/${journalId}`,
    payload,
  );
  return response.data;
}

export async function postOpeningBalance(journalId: number): Promise<OpeningBalance> {
  if (USE_MOCK_API) {
    const current = readMockOpeningBalance();
    if (current?.journalId === journalId) {
      const posted: OpeningBalance = { ...current, status: 'POSTED' };
      writeMockOpeningBalance(posted);
      return posted;
    }

    const posted = await postJournal(journalId);
    return fromJournal(posted);
  }

  const response = await publicApi.post<OpeningBalance>(
    `${OPENING_BALANCE_ENDPOINT}/${journalId}/post`,
  );
  return response.data;
}

export const saveOpeningBalanceDraft = createOpeningBalance;
