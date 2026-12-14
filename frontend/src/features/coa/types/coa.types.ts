import type { AccountGroup, AccountStatus, NormalBalance } from '../../../shared/types/account';
export type { AccountGroup, AccountStatus, NormalBalance } from '../../../shared/types/account';

export interface Account {
  code: string;
  name: string;
  group: AccountGroup;
  subcategory: string | null;
  normalBalance: NormalBalance;
  status: AccountStatus;
  createdAt: string;
  updatedAt: string;
}

export interface AccountListQuery {
  search: string;
  group: '' | AccountGroup;
  status: '' | AccountStatus;
  page: number;
  pageSize: number;
}

export interface PaginatedAccountResult {
  items: Account[];
  total: number;
  page: number;
  pageSize: number;
}

export interface CreateAccountRequest {
  code: string;
  name: string;
  group: AccountGroup;
  subcategory: string | null;
  normalBalance: NormalBalance;
  status: AccountStatus;
}

export type UpdateAccountRequest = CreateAccountRequest;

export interface AccountImportResult {
  created: number;
  skipped: number;
}

export interface AccountImportIssue {
  row: number | null;
  field: string;
  message: string;
}
