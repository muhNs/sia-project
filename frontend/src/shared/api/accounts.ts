import type { Account } from '../types/account';
import { USE_MOCK_API } from '../config';
import { readStore } from '../mock/store';
import { request } from './http';
export async function getAccountOptions(includeInactive = false): Promise<Account[]> {
  if (!USE_MOCK_API) return request(`/accounts/options${includeInactive ? '' : '?status=ACTIVE'}`);
  return readStore().accounts.filter(account => includeInactive || account.status === 'ACTIVE').sort((a,b) => a.code.localeCompare(b.code));
}
