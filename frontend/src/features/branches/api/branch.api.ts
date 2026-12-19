import { publicApi } from '@/lib/http';
import type { AccountingConfig, Branch, BranchInput, BranchPage, BranchQuery } from '../types/branch.types';

export async function getBranches(params: BranchQuery, signal?: AbortSignal) {
  return (await publicApi.get<BranchPage>('/branches', { params, signal })).data;
}

export async function getAllBranches(signal: AbortSignal): Promise<Branch[]> {
  const branches: Branch[] = [];
  let page = 1;
  let totalPages: number;
  do {
    const result = await getBranches({ page, pageSize: 100 }, signal);
    branches.push(...result.items);
    totalPages = result.totalPages;
    page += 1;
  } while (page <= totalPages);
  return branches;
}

export async function getBranch(id: number, signal?: AbortSignal) {
  return (await publicApi.get<Branch>('/branches/' + id, { signal })).data;
}

export async function saveBranch(input: BranchInput, id?: number) {
  return id
    ? (await publicApi.put<Branch>('/branches/' + id, input)).data
    : (await publicApi.post<Branch>('/branches', input)).data;
}

export async function setBranchStatus(id: number, status: boolean) {
  return (await publicApi.patch<Branch>('/branches/' + id + '/status', { status })).data;
}

export async function getAccountingConfig(id: number, signal?: AbortSignal) {
  return (await publicApi.get<AccountingConfig>('/branches/' + id + '/accounting-config', { signal })).data;
}

export async function saveAccountingConfig(id: number, input: AccountingConfig) {
  const { data, headers } = await publicApi.put<AccountingConfig>('/branches/' + id + '/accounting-config', {
    journalCashBankAccountCodes: input.journalCashBankAccountCodes,
    dashboardCashAccountCodes: input.dashboardCashAccountCodes,
    dashboardCoverageStart: input.dashboardCoverageStart,
  });
  return { data, impact: headers['x-accounting-config-impact'] as string | undefined };
}
