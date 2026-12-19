export interface BranchSummary {
  id: number;
  code: string;
  name: string;
}

export interface Branch extends BranchSummary {
  address: string | null;
  status: boolean;
  createdAt: string;
  updatedAt: string;
}

export type BranchInput = Pick<Branch, 'code' | 'name' | 'address'>;
export type BranchStatus = 'ALL' | 'ACTIVE' | 'INACTIVE';

export interface BranchQuery {
  search?: string;
  status?: BranchStatus;
  page?: number;
  pageSize?: number;
}

export interface BranchPage {
  items: Branch[];
  total: number;
  page: number;
  pageSize: number;
  totalPages: number;
}

export interface AccountingConfig {
  journalCashBankAccountCodes: string[];
  dashboardCashAccountCodes: string[];
  dashboardCoverageStart: string | null;
}
