import type { BranchSummary } from '@/features/branches/types/branch.types';
import type { AccountGroup, AccountStatus, NormalBalance } from '../../../shared/types/account';

export type JournalStatus = 'DRAFT' | 'POSTED';
export type JournalSource = 'MANUAL' | 'AI_AGENT';
export type JournalType = 'GENERAL' | 'OPENING';

export interface JournalLine {
  id: number;
  accountCode: string;
  accountName: string;
  debit: string | number;
  credit: string | number;
}

export interface Journal {
  branchId?: number;
  branch?: BranchSummary;
  id: number;
  transactionCode: string;
  transactionDate: string;
  description: string;
  status: JournalStatus;
  source: JournalSource;
  type: JournalType;
  createdBy: number;
  createdByName: string | null;
  createdAt: string;
  lines: JournalLine[];
}

export interface JournalListQuery {
  branchId?: number;
  search: string;
  dateFrom: string;
  dateTo: string;
  status: '' | JournalStatus;
  source: '' | JournalSource;
  accountCode: string;
  page: number;
  pageSize: number;
}

export interface JournalSummary {
  total: number;
  draftCount: number;
  postedCount: number;
  postedTotalDebit: string;
  postedTotalCredit: string;
}

export interface PaginatedJournalResult extends JournalSummary {
  items: Journal[];
  page: number;
  pageSize: number;
}

export interface AccountOption {
  id?: number;
  code: string;
  name: string;
  group: AccountGroup;
  normalBalance: NormalBalance;
  status: AccountStatus;
}

export interface DraftJournalLineInput {
  clientId: string;
  accountCode: string;
  debit: number | string;
  credit: number | string;
}

export interface DraftJournalInput {
  clientId: string;
  transactionCode: string;
  transactionDate: string;
  description: string;
  lines: DraftJournalLineInput[];
}

export interface JournalDraftPayload {
  transactionCode: string;
  transactionDate: string;
  description: string;
  lines: Array<{ accountCode: string; debit: string | number; credit: string | number }>;
}

export interface CreateJournalBatchRequest {
  journals: JournalDraftPayload[];
  type?: JournalType;
  source?: JournalSource;
  idempotencyKey?: string;
  proposalId?: string;
  proposalVersion?: number;
}

export interface CreateJournalBatchResponse {
  created: number;
  journalIds: number[];
  transactionCodes: string[];
  cashClassificationConfigured?: boolean;
}

export interface JournalTransactionValidation {
  isValid: boolean;
  totalDebit: bigint;
  totalCredit: bigint;
  errors: string[];
}
