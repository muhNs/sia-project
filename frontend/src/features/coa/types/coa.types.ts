import type { BranchSummary } from '@/features/branches/types/branch.types';
import type { AccountGroup, AccountStatus, NormalBalance } from '../../../shared/types/account';
export type { AccountGroup, AccountStatus, NormalBalance } from '../../../shared/types/account';

export interface Account {
  accountId: number;
  branchId: number;
  branch: BranchSummary;
  reportGroup: string | null;
  code: string;
  name: string;
  group: AccountGroup;
  subcategory: string | null;
  normalBalance: NormalBalance;
  status: AccountStatus;
  createdAt: string;
  updatedAt: string;
}

export interface ReportGroupOption { value: string; label: string; kategori_akun: AccountGroup }

export interface AccountListQuery {
  branchId?: number;
  reportGroup?: string;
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
  reportGroup: string;
  code: string;
  name: string;
  group: AccountGroup;
  subcategory: string | null;
  normalBalance: NormalBalance;
  status: AccountStatus;
}

export type UpdateAccountRequest = CreateAccountRequest & { confirmReportGroupChange?: boolean };

export interface AccountImportResult {
  created: number;
  skipped: number;
}

export interface AccountImportIssue {
  row: number | null;
  field: string;
  message: string;
}
