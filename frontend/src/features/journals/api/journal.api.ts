import { publicApi } from '@/lib/http';
import { csvDocument, csvTextCell } from '@/shared/csv';
import { USE_MOCK_API } from '@/shared/config';
import { readStore, transactStore } from '@/shared/mock/store';
import type { MockDatabase, StoredJournal } from '@/shared/mock/store';
import { fromMinor, toMinor } from '@/shared/money';
import { requireMockUser } from '@/features/auth/api/auth.api';
import { validateJournal } from '../journal.validation';
import type {
  AccountOption,
  CreateJournalBatchRequest,
  CreateJournalBatchResponse,
  Journal,
  JournalDraftPayload,
  JournalListQuery,
  JournalSource,
  JournalStatus,
  JournalType,
  PaginatedJournalResult,
} from '../types/journal.types';

const JOURNALS_ENDPOINT = '/journals';
const ACCOUNT_OPTIONS_ENDPOINT = '/coa/options';

interface JournalLineApiResponse {
  id: number;
  accountCode: string;
  accountName: string;
  debit: string;
  credit: string;
}

interface JournalApiResponse {
  id: number;
  transactionCode: string;
  transactionDate: string;
  description: string;
  status: JournalStatus;
  source: JournalSource;
  type: JournalType;
  createdBy: number;
  createdAt: string;
  lines: JournalLineApiResponse[];
}

interface JournalPageApiResponse {
  items: JournalApiResponse[];
  total: number;
  page: number;
  pageSize: number;
  draftCount: number;
  postedCount: number;
}

interface AccountOptionApiResponse {
  accountCode: string;
  accountName: string;
  category: AccountOption['group'];
  normalBalance: AccountOption['normalBalance'];
  status: AccountOption['status'];
}

interface JournalDraftApiPayload {
  transactionCode: string;
  transactionDate: string;
  description: string;
  lines: Array<{ accountCode: string; debit: string; credit: string }>;
}

interface CreateJournalBatchApiRequest {
  journals: JournalDraftApiPayload[];
  type?: JournalType;
  source?: JournalSource;
  proposalId?: string;
  proposalVersion?: number;
}

function decimalToNumber(value: string): number {
  return fromMinor(toMinor(value));
}

function numberToDecimal(value: number): string {
  const minor = toMinor(value);
  const whole = Math.floor(minor / 100);
  const decimals = String(minor % 100).padStart(2, '0');
  return `${whole}.${decimals}`;
}

function fromApiJournal(journal: JournalApiResponse): Journal {
  return {
    ...journal,
    lines: journal.lines.map(line => ({
      id: line.id,
      accountCode: line.accountCode,
      accountName: line.accountName,
      debit: decimalToNumber(line.debit),
      credit: decimalToNumber(line.credit),
    })),
  };
}

function toApiDraft(input: JournalDraftPayload): JournalDraftApiPayload {
  return {
    transactionCode: input.transactionCode.trim(),
    transactionDate: input.transactionDate,
    description: input.description.trim(),
    lines: input.lines.map(line => ({
      accountCode: line.accountCode,
      debit: numberToDecimal(line.debit),
      credit: numberToDecimal(line.credit),
    })),
  };
}

function toApiParams(query: JournalListQuery) {
  return {
    search: query.search.trim() || undefined,
    date_from: query.dateFrom || undefined,
    date_to: query.dateTo || undefined,
    status: query.status || undefined,
    source: query.source || undefined,
    account_code: query.accountCode || undefined,
    page: query.page,
    page_size: query.pageSize,
  };
}

function checkQuery(query: JournalListQuery) {
  if (query.dateFrom && query.dateTo && query.dateFrom > query.dateTo) {
    throw new Error('Tanggal mulai harus sebelum atau sama dengan tanggal akhir.');
  }
  if (query.search.trim().length > 100 || query.accountCode.length > 20) {
    throw new Error('Filter jurnal terlalu panjang.');
  }
  if (
    !Number.isSafeInteger(query.page)
    || query.page < 1
    || !Number.isSafeInteger(query.pageSize)
    || query.pageSize < 1
    || query.pageSize > 100
  ) throw new Error('Paginasi jurnal tidak valid.');
}

function mockAccountOptions(db: MockDatabase): AccountOption[] {
  return db.accounts.map(account => ({
    code: account.code,
    name: account.name,
    group: account.group,
    normalBalance: account.normalBalance,
    status: account.status,
  }));
}

function materialize(journal: StoredJournal, db: MockDatabase): Journal {
  return {
    ...journal,
    lines: journal.lines.map(line => {
      const account = db.accounts.find(item => item.id === line.accountId);
      return {
        id: line.id,
        accountCode: account?.code ?? String(line.accountId),
        accountName: account?.name ?? 'Akun historis',
        debit: fromMinor(line.debitMinor),
        credit: fromMinor(line.creditMinor),
      };
    }),
  };
}

export function filterJournals(journals: Journal[], query: JournalListQuery): Journal[] {
  const keyword = query.search.trim().toLowerCase();
  return journals.filter(journal =>
    (!query.dateFrom || journal.transactionDate >= query.dateFrom)
    && (!query.dateTo || journal.transactionDate <= query.dateTo)
    && (!query.status || journal.status === query.status)
    && (!query.source || journal.source === query.source)
    && (!query.accountCode || journal.lines.some(line => line.accountCode === query.accountCode))
    && (!keyword || [
      journal.transactionCode,
      journal.description,
      ...journal.lines.flatMap(line => [line.accountCode, line.accountName]),
    ].some(value => value.toLowerCase().includes(keyword)))
  ).sort((a, b) => b.transactionDate.localeCompare(a.transactionDate) || b.id - a.id);
}

export async function getJournalAccountOptions(
  includeInactive = false,
  signal?: AbortSignal,
): Promise<AccountOption[]> {
  if (!USE_MOCK_API) {
    const statuses: AccountOption['status'][] = includeInactive ? ['ACTIVE', 'INACTIVE'] : ['ACTIVE'];
    const responses = await Promise.all(statuses.map(status =>
      publicApi.get<AccountOptionApiResponse[]>(ACCOUNT_OPTIONS_ENDPOINT, {
        params: { status },
        signal,
      }),
    ));
    return responses.flatMap(response => response.data).map(account => ({
      code: account.accountCode,
      name: account.accountName,
      group: account.category,
      normalBalance: account.normalBalance,
      status: account.status,
    })).sort((a, b) => a.code.localeCompare(b.code));
  }

  const accounts = mockAccountOptions(readStore());
  return accounts
    .filter(account => includeInactive || account.status === 'ACTIVE')
    .sort((a, b) => a.code.localeCompare(b.code));
}

export async function getJournals(
  query: JournalListQuery,
  signal?: AbortSignal,
): Promise<PaginatedJournalResult> {
  checkQuery(query);
  if (!USE_MOCK_API) {
    const response = await publicApi.get<JournalPageApiResponse>(JOURNALS_ENDPOINT, {
      params: toApiParams(query),
      signal,
    });
    return {
      items: response.data.items.map(fromApiJournal),
      total: response.data.total,
      page: response.data.page,
      pageSize: response.data.pageSize,
      draftCount: response.data.draftCount,
      postedCount: response.data.postedCount,
    };
  }

  signal?.throwIfAborted();
  requireMockUser();
  const db = readStore();
  const filtered = filterJournals(db.journals.map(journal => materialize(journal, db)), query);
  const draftCount = filtered.filter(journal => journal.status === 'DRAFT').length;
  return {
    items: filtered.slice((query.page - 1) * query.pageSize, query.page * query.pageSize),
    total: filtered.length,
    page: query.page,
    pageSize: query.pageSize,
    draftCount,
    postedCount: filtered.length - draftCount,
  };
}

export async function getJournal(id: number, signal?: AbortSignal): Promise<Journal> {
  if (!USE_MOCK_API) {
    const response = await publicApi.get<JournalApiResponse>(`${JOURNALS_ENDPOINT}/${id}`, { signal });
    return fromApiJournal(response.data);
  }
  signal?.throwIfAborted();
  requireMockUser();
  const db = readStore();
  const journal = db.journals.find(item => item.id === id);
  if (!journal) throw new Error('Jurnal tidak ditemukan.');
  return materialize(journal, db);
}

function validate(input: JournalDraftPayload, db: MockDatabase) {
  const result = validateJournal(input, mockAccountOptions(db));
  if (!result.isValid) throw new Error(result.errors.join(' '));
}

function ensureRole() {
  const actor = requireMockUser();
  if (actor.role !== 'ADMIN' && actor.role !== 'ACCOUNTANT') {
    throw new Error('Role tidak dapat mengelola jurnal.');
  }
  return actor;
}

function editable(db: MockDatabase, id: number) {
  const actor = ensureRole();
  const journal = db.journals.find(item => item.id === id);
  if (!journal) throw new Error('Jurnal tidak ditemukan.');
  if (journal.status !== 'DRAFT') throw new Error('Jurnal POSTED terkunci dari perubahan biasa.');
  if (actor.role !== 'ADMIN' && actor.id !== journal.createdBy) {
    throw new Error('Hanya pembuat jurnal atau Admin dapat mengelola jurnal ini.');
  }
  return journal;
}

function linesFor(input: JournalDraftPayload, db: MockDatabase) {
  return input.lines.map((line, index) => {
    const account = db.accounts.find(item => item.code === line.accountCode);
    if (!account) throw new Error(`Akun ${line.accountCode} tidak ditemukan.`);
    return {
      id: index + 1,
      accountId: account.id,
      debitMinor: toMinor(line.debit),
      creditMinor: toMinor(line.credit),
    };
  });
}

export async function createJournalDraftBatch(
  payload: CreateJournalBatchRequest,
): Promise<CreateJournalBatchResponse> {
  if (!USE_MOCK_API) {
    const body: CreateJournalBatchApiRequest = {
      journals: payload.journals.map(toApiDraft),
      type: payload.type,
      source: payload.source,
      proposalId: payload.proposalId,
      proposalVersion: payload.proposalVersion,
    };
    const response = await publicApi.post<CreateJournalBatchResponse>(
      `${JOURNALS_ENDPOINT}/batch`,
      body,
      { headers: { 'Idempotency-Key': payload.idempotencyKey ?? crypto.randomUUID() } },
    );
    return response.data;
  }

  const actor = ensureRole();
  if (!payload.journals.length) throw new Error('Batch harus berisi minimal satu jurnal.');
  if (payload.type && payload.type !== 'GENERAL') throw new Error('Jenis jurnal tidak valid.');
  if (payload.source && !['MANUAL', 'AI_AGENT'].includes(payload.source)) throw new Error('Sumber jurnal tidak valid.');
  return transactStore(db => {
    const key = `journals:${actor.id}:${payload.idempotencyKey ?? crypto.randomUUID()}`;
    if (db.operations[key]) {
      const existing = db.journals.filter(journal => db.operations[key].includes(journal.id));
      return {
        created: existing.length,
        journalIds: existing.map(journal => journal.id),
        transactionCodes: existing.map(journal => journal.transactionCode),
      };
    }
    if (payload.proposalId && db.journals.some(journal => journal.proposalId === payload.proposalId)) {
      throw new Error('Usulan ini sudah disimpan.');
    }
    let nextId = Math.max(0, ...db.journals.map(journal => journal.id), ...Object.values(db.operations).flat()) + 1;
    const used = new Set(db.journals.map(journal => journal.transactionCode.toUpperCase()));
    const created: StoredJournal[] = payload.journals.map(input => {
      validate(input, db);
      const id = nextId++;
      let code = input.transactionCode.trim();
      if (!code) {
        let sequence = id;
        do code = `TRX-${String(sequence++).padStart(5, '0')}`; while (used.has(code));
      }
      if (used.has(code.toUpperCase())) throw new Error(`Kode transaksi ${code} sudah digunakan.`);
      used.add(code.toUpperCase());
      return {
        id,
        transactionCode: code,
        transactionDate: input.transactionDate,
        description: input.description.trim(),
        createdAt: new Date().toISOString(),
        createdBy: actor.id,
        status: 'DRAFT',
        type: payload.type ?? 'GENERAL',
        source: payload.source ?? 'MANUAL',
        lines: linesFor(input, db),
        proposalId: payload.proposalId,
        proposalVersion: payload.proposalVersion,
      };
    });
    db.journals.push(...created);
    db.operations[key] = created.map(journal => journal.id);
    return {
      created: created.length,
      journalIds: created.map(journal => journal.id),
      transactionCodes: created.map(journal => journal.transactionCode),
    };
  });
}

export async function updateJournal(id: number, input: JournalDraftPayload): Promise<Journal> {
  if (!USE_MOCK_API) {
    const response = await publicApi.put<JournalApiResponse>(
      `${JOURNALS_ENDPOINT}/${id}`,
      toApiDraft(input),
    );
    return fromApiJournal(response.data);
  }
  return transactStore(db => {
    const journal = editable(db, id);
    validate(input, db);
    const code = input.transactionCode.trim();
    if (!code || db.journals.some(item => item.id !== id && item.transactionCode.toUpperCase() === code.toUpperCase())) {
      throw new Error('Kode transaksi kosong atau sudah digunakan.');
    }
    Object.assign(journal, {
      transactionCode: code,
      transactionDate: input.transactionDate,
      description: input.description.trim(),
      lines: linesFor(input, db),
    });
    return materialize(journal, db);
  });
}

export async function deleteJournal(id: number): Promise<void> {
  if (!USE_MOCK_API) {
    await publicApi.delete(`${JOURNALS_ENDPOINT}/${id}`);
    return;
  }
  transactStore(db => {
    editable(db, id);
    db.journals = db.journals.filter(journal => journal.id !== id);
  });
}

export async function postJournal(id: number): Promise<Journal> {
  if (!USE_MOCK_API) {
    const response = await publicApi.post<JournalApiResponse>(`${JOURNALS_ENDPOINT}/${id}/post`);
    return fromApiJournal(response.data);
  }
  return transactStore(db => {
    const journal = editable(db, id);
    validate(materialize(journal, db), db);
    journal.status = 'POSTED';
    return materialize(journal, db);
  });
}

export function journalsToCsv(journals: Journal[]): string {
  const rows: unknown[][] = [[
    'Tanggal',
    'Kode Transaksi',
    'Deskripsi',
    'Jenis',
    'Status',
    'Sumber',
    'Kode Akun',
    'Nama Akun',
    'Debit',
    'Kredit',
  ]];
  for (const journal of journals) {
    for (const line of journal.lines) {
      rows.push([
        journal.transactionDate,
        journal.transactionCode,
        journal.description,
        journal.type,
        journal.status,
        journal.source,
        line.accountCode,
        line.accountName,
        numberToDecimal(line.debit),
        numberToDecimal(line.credit),
      ]);
    }
  }
  return csvDocument(rows.map(row => row.map(value => csvTextCell(value))));
}

export async function exportJournalCsv(query: JournalListQuery): Promise<string> {
  checkQuery(query);
  if (!USE_MOCK_API) {
    const response = await publicApi.get<JournalApiResponse[]>(`${JOURNALS_ENDPOINT}/export`, {
      params: toApiParams(query),
    });
    return journalsToCsv(response.data.map(fromApiJournal));
  }
  requireMockUser();
  const db = readStore();
  return journalsToCsv(filterJournals(db.journals.map(journal => materialize(journal, db)), query));
}
