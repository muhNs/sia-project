import type { AccountStatus, NormalBalance } from '@/shared/types/account';

export type BalanceSide = NormalBalance | null;
export type LedgerJournalType = 'GENERAL' | 'OPENING';

import type { BranchSummary } from '@/features/branches/types/branch.types';

export interface LedgerAccountOption {
  id?: number;
  code: string;
  name: string;
  normalBalance: NormalBalance;
  status: AccountStatus;
}

export interface LedgerPeriod {
  dateFrom: string;
  dateTo: string;
}

export interface LedgerEntry {
  id: number;
  journalId: number;
  journalCode: string;
  journalType: LedgerJournalType;
  lineNo: number;
  transactionDate: string;
  description: string;
  debit: string;
  credit: string;
  runningBalance: string;
  runningBalanceSide: BalanceSide;
}

export interface LedgerFilters {
  branchId?: number;
  accountCode: string;
  dateFrom: string;
  dateTo: string;
  page: number;
  pageSize: number;
}

export interface LedgerSummary {
  openingBalance: string;
  openingBalanceSide: BalanceSide;
  totalDebit: string;
  totalCredit: string;
  closingBalance: string;
  closingBalanceSide: BalanceSide;
}

export interface LedgerPagination {
  page: number;
  pageSize: number;
  totalItems: number;
  totalPages: number;
}

export interface LedgerExportResponse {
  branch?: BranchSummary;
  account: LedgerAccountOption;
  period: LedgerPeriod;
  summary: LedgerSummary;
  entries: LedgerEntry[];
}

export interface LedgerResponse extends LedgerExportResponse {
  pagination: LedgerPagination;
}
