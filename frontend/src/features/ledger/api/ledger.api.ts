import { publicApi } from '@/lib/http';
import { USE_MOCK_API } from '@/shared/config';
import { readStore } from '@/shared/mock/store';
import type { AccountStatus, NormalBalance } from '@/shared/types/account';
import { getLedgerFilterError } from '../ledger.validation';
import type {
  BalanceSide,
  LedgerAccountOption,
  LedgerEntry,
  LedgerExportResponse,
  LedgerFilters,
  LedgerResponse,
} from '../types/ledger.types';

const LEDGER_ENDPOINT = '/ledger';
const ACCOUNT_OPTIONS_ENDPOINT = '/coa/options';

interface AccountOptionApiResponse {
  accountCode: string;
  accountName: string;
  normalBalance: NormalBalance;
  status: AccountStatus;
}

function validateFilters(filters: LedgerFilters) {
  const error = getLedgerFilterError(filters);
  if (error) throw new Error(error);
  if (!Number.isInteger(filters.page) || filters.page < 1) {
    throw new Error('Nomor halaman tidak valid.');
  }
  if (!Number.isInteger(filters.pageSize) || filters.pageSize < 1 || filters.pageSize > 100) {
    throw new Error('Jumlah baris per halaman harus antara 1 dan 100.');
  }
}

function buildLedgerParams(filters: LedgerFilters) {
  return new URLSearchParams({
    account_code: filters.accountCode,
    date_from: filters.dateFrom,
    date_to: filters.dateTo,
    page: String(filters.page),
    page_size: String(filters.pageSize),
  });
}

function formatMinor(minor: number) {
  const sign = minor < 0 ? '-' : '';
  const absolute = Math.abs(minor);
  return `${sign}${Math.floor(absolute / 100)}.${String(absolute % 100).padStart(2, '0')}`;
}

function normalizedBalance(
  debitMinor: number,
  creditMinor: number,
  normalBalance: NormalBalance,
) {
  const netDebit = debitMinor - creditMinor;
  return normalBalance === 'DEBIT' ? netDebit : -netDebit;
}

function balanceSide(value: number, normalBalance: NormalBalance): BalanceSide {
  if (value === 0) return null;
  if (value > 0) return normalBalance;
  return normalBalance === 'DEBIT' ? 'CREDIT' : 'DEBIT';
}

function getMockLedger(filters: LedgerFilters, signal?: AbortSignal, exportAll = false): LedgerResponse {
  signal?.throwIfAborted();
  const database = readStore();
  const account = database.accounts.find((item) => item.code === filters.accountCode);
  if (!account) throw new Error('Akun tidak ditemukan.');

  const allLines = database.journals
    .filter((journal) => journal.status === 'POSTED')
    .flatMap((journal) =>
      journal.lines
        .filter((line) => line.accountId === account.id)
        .map((line) => ({ journal, line })),
    )
    .sort(
      (left, right) =>
        left.journal.transactionDate.localeCompare(right.journal.transactionDate)
        || (left.journal.type === right.journal.type ? 0 : left.journal.type === 'OPENING' ? -1 : 1)
        || left.journal.id - right.journal.id
        || left.line.id - right.line.id,
    );

  const openingLines = allLines.filter(
    ({ journal }) =>
      journal.transactionDate < filters.dateFrom
      || (journal.transactionDate === filters.dateFrom && journal.type === 'OPENING'),
  );
  const periodLines = allLines.filter(
    ({ journal }) =>
      journal.transactionDate >= filters.dateFrom
      && journal.transactionDate <= filters.dateTo
      && !(journal.transactionDate === filters.dateFrom && journal.type === 'OPENING'),
  );

  const sum = (lines: typeof allLines, key: 'debitMinor' | 'creditMinor') =>
    lines.reduce((total, { line }) => total + line[key], 0);
  const openingBalance = normalizedBalance(
    sum(openingLines, 'debitMinor'),
    sum(openingLines, 'creditMinor'),
    account.normalBalance,
  );

  let runningBalance = openingBalance;
  const entries: LedgerEntry[] = periodLines.map(({ journal, line }) => {
    runningBalance += normalizedBalance(line.debitMinor, line.creditMinor, account.normalBalance);
    return {
      id: journal.id * 1_000 + line.id,
      journalId: journal.id,
      journalCode: journal.transactionCode,
      journalType: journal.type,
      lineNo: line.id,
      transactionDate: journal.transactionDate,
      description: journal.description,
      debit: formatMinor(line.debitMinor),
      credit: formatMinor(line.creditMinor),
      runningBalance: formatMinor(runningBalance),
      runningBalanceSide: balanceSide(runningBalance, account.normalBalance),
    };
  });

  const totalDebit = sum(periodLines, 'debitMinor');
  const totalCredit = sum(periodLines, 'creditMinor');
  const totalPages = Math.ceil(entries.length / filters.pageSize);
  const start = (filters.page - 1) * filters.pageSize;

  return {
    account: {
      code: account.code,
      name: account.name,
      normalBalance: account.normalBalance,
      status: account.status,
    },
    period: { dateFrom: filters.dateFrom, dateTo: filters.dateTo },
    summary: {
      openingBalance: formatMinor(openingBalance),
      openingBalanceSide: balanceSide(openingBalance, account.normalBalance),
      totalDebit: formatMinor(totalDebit),
      totalCredit: formatMinor(totalCredit),
      closingBalance: formatMinor(runningBalance),
      closingBalanceSide: balanceSide(runningBalance, account.normalBalance),
    },
    entries: exportAll ? entries : entries.slice(start, start + filters.pageSize),
    pagination: {
      page: filters.page,
      pageSize: filters.pageSize,
      totalItems: entries.length,
      totalPages,
    },
  };
}

export async function getLedgerAccounts(signal?: AbortSignal): Promise<LedgerAccountOption[]> {
  if (USE_MOCK_API) {
    signal?.throwIfAborted();
    return readStore().accounts
      .map(({ code, name, normalBalance, status }) => ({ code, name, normalBalance, status }))
      .sort((left, right) => left.code.localeCompare(right.code));
  }

  const statuses: AccountStatus[] = ['ACTIVE', 'INACTIVE'];
  const responses = await Promise.all(
    statuses.map((status) =>
      publicApi.get<AccountOptionApiResponse[]>(ACCOUNT_OPTIONS_ENDPOINT, {
        params: { status },
        signal,
      }),
    ),
  );

  const accounts = responses.flatMap((response) =>
    response.data.map((account) => ({
      code: account.accountCode,
      name: account.accountName,
      normalBalance: account.normalBalance,
      status: account.status,
    })),
  );

  return [...new Map(accounts.map((account) => [account.code, account])).values()]
    .sort((left, right) => left.code.localeCompare(right.code));
}

export async function getLedger(
  filters: LedgerFilters,
  signal?: AbortSignal,
): Promise<LedgerResponse> {
  validateFilters(filters);
  if (USE_MOCK_API) return getMockLedger(filters, signal);

  const response = await publicApi.get<LedgerResponse>(LEDGER_ENDPOINT, {
    params: buildLedgerParams(filters),
    signal,
  });
  return response.data;
}

export async function getLedgerExport(
  filters: LedgerFilters,
  signal?: AbortSignal,
): Promise<LedgerExportResponse> {
  validateFilters(filters);
  if (USE_MOCK_API) {
    const { account, period, summary, entries } = getMockLedger(filters, signal, true);
    return { account, period, summary, entries };
  }
  const response = await publicApi.get<LedgerExportResponse>(`${LEDGER_ENDPOINT}/export`, {
    params: {
      account_code: filters.accountCode,
      date_from: filters.dateFrom,
      date_to: filters.dateTo,
    },
    signal,
  });
  return response.data;
}
