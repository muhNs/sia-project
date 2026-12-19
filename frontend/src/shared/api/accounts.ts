import { publicApi } from '@/lib/http';
import type { Account, AccountGroup, AccountStatus, NormalBalance } from '../types/account';
import { USE_MOCK_API } from '../config';
import { readStore } from '../mock/store';

export interface AccountOption {
  accountId: number;
  branchId: number;
  accountCode: string;
  accountName: string;
  category: AccountGroup;
  normalBalance: NormalBalance;
  status: AccountStatus;
  reportGroup: string | null;
}

export async function fetchAccountOptions(
  status: AccountStatus, branchId?: number, signal?: AbortSignal,
): Promise<AccountOption[]> {
  return (await publicApi.get<AccountOption[]>('/coa/options', { params: { status, branchId }, signal })).data;
}

export async function getAccountOptions(includeInactive = false, branchId?: number, signal?: AbortSignal): Promise<Account[]> {
  if (USE_MOCK_API) {
    return readStore().accounts.filter(account => includeInactive || account.status === 'ACTIVE').sort((a,b) => a.code.localeCompare(b.code));
  }
  const statuses: AccountStatus[] = includeInactive ? ['ACTIVE', 'INACTIVE'] : ['ACTIVE'];
  const groups = await Promise.all(statuses.map(status => fetchAccountOptions(status, branchId, signal)));
  return groups.flat().map((account) => ({
    id: account.accountId, code: account.accountCode, name: account.accountName,
    group: account.category, normalBalance: account.normalBalance, status: account.status, createdAt: '', updatedAt: '',
  })).sort((a,b) => a.code.localeCompare(b.code));
}
