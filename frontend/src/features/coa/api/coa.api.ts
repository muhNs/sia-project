import { publicApi } from '../../../lib/http';
import type {
  Account,
  AccountGroup,
  AccountImportResult,
  AccountListQuery,
  AccountStatus,
  CreateAccountRequest,
  NormalBalance,
  PaginatedAccountResult,
  ReportGroupOption,
  UpdateAccountRequest,
} from '../types/coa.types';

const COA_ENDPOINT = '/coa';

export async function importAccounts(file: File): Promise<AccountImportResult> {
  const form = new FormData();
  form.append('file', file);
  const response = await publicApi.post<AccountImportResult>(`${COA_ENDPOINT}/import`, form, {
    // Override even a default JSON header; the browser supplies the multipart boundary.
    headers: { 'Content-Type': false },
  });
  return response.data;
}

interface AccountApiResponse {
  accountId: number;
  branchId: number;
  branch: Account['branch'];
  report_group: Account['reportGroup'];
  kode_akun: string;
  nama_akun: string;
  kategori_akun: AccountGroup;
  subkategori_akun: string | null;
  saldo_normal: NormalBalance;
  status: AccountStatus;
  created_at: string;
  updated_at: string;
}

interface AccountPageApiResponse {
  items: AccountApiResponse[];
  total: number;
  page: number;
  page_size: number;
}

interface AccountApiRequest {
  report_group: CreateAccountRequest['reportGroup'];
  kode_akun: string;
  nama_akun: string;
  kategori_akun: AccountGroup;
  subkategori_akun: string | null;
  saldo_normal: NormalBalance;
  status: AccountStatus;
}

function fromApiAccount(account: AccountApiResponse): Account {
  return {
    accountId: account.accountId,
    branchId: account.branchId,
    branch: account.branch,
    reportGroup: account.report_group,
    code: account.kode_akun,
    name: account.nama_akun,
    group: account.kategori_akun,
    subcategory: account.subkategori_akun,
    normalBalance: account.saldo_normal,
    status: account.status,
    createdAt: account.created_at,
    updatedAt: account.updated_at,
  };
}

function toApiAccount(payload: CreateAccountRequest): AccountApiRequest {
  return {
    report_group: payload.reportGroup,
    kode_akun: payload.code.trim(),
    nama_akun: payload.name.trim(),
    kategori_akun: payload.group,
    subkategori_akun: payload.subcategory?.trim() || null,
    saldo_normal: payload.normalBalance,
    status: payload.status,
  };
}

function toAccountParams(query: AccountListQuery) {
  return {
    branchId: query.branchId,
    report_group: query.reportGroup || undefined,
    search: query.search.trim() || undefined,
    kategori_akun: query.group || undefined,
    status: query.status || undefined,
    page: query.page,
    page_size: query.pageSize,
  };
}

export async function getAccounts(
  query: AccountListQuery,
  signal?: AbortSignal,
): Promise<PaginatedAccountResult> {
  const response = await publicApi.get<AccountPageApiResponse>(COA_ENDPOINT, {
    params: toAccountParams(query),
    signal,
  });

  return {
    items: response.data.items.map(fromApiAccount),
    total: response.data.total,
    page: response.data.page,
    pageSize: response.data.page_size,
  };
}

export async function createAccount(payload: CreateAccountRequest): Promise<Account> {
  const response = await publicApi.post<AccountApiResponse>(COA_ENDPOINT, toApiAccount(payload));
  return fromApiAccount(response.data);
}

export async function updateAccount(
  accountCode: string,
  payload: UpdateAccountRequest,
): Promise<Account> {
  const response = await publicApi.put<AccountApiResponse>(
    `${COA_ENDPOINT}/${encodeURIComponent(accountCode)}`,
    { ...toApiAccount(payload), confirmReportGroupChange: payload.confirmReportGroupChange },
  );
  return fromApiAccount(response.data);
}

export async function getAccount(code: string, branchId?: number, signal?: AbortSignal): Promise<Account> {
  const { data } = await publicApi.get<AccountApiResponse>(`${COA_ENDPOINT}/${encodeURIComponent(code)}`, { params: { branchId }, signal });
  return fromApiAccount(data);
}

export async function getReportGroups(signal?: AbortSignal) {
  return (await publicApi.get<ReportGroupOption[]>(`${COA_ENDPOINT}/report-groups`, { signal })).data;
}

export async function deleteAccount(accountCode: string): Promise<void> {
  await publicApi.delete(`${COA_ENDPOINT}/${encodeURIComponent(accountCode)}`);
}
