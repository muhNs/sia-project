import type { AccountGroup, AccountStatus, NormalBalance } from '../../../shared/types/account';

export type JournalStatus = 'DRAFT' | 'POSTED';
export type JournalSource = 'MANUAL' | 'AI_AGENT';
export type JournalType = 'GENERAL' | 'OPENING';

export interface JournalLine {
  id: number;
  accountCode: string;
  accountName: string;
  debit: number;
  credit: number;
}

export interface Journal {
  id: number;
  transactionCode: string;
  transactionDate: string;
  description: string;
  status: JournalStatus;
  source: JournalSource;
  type: JournalType;
  createdBy: number;
  createdAt: string;
  lines: JournalLine[];
}

export interface JournalListQuery {
  search: string;
  dateFrom: string;
  dateTo: string;
  status: '' | JournalStatus;
  source: '' | JournalSource;
  accountCode: string;
  page: number;
  pageSize: number;
}

export interface PaginatedJournalResult {
  items: Journal[];
  total: number;
  page: number;
  pageSize: number;
  draftCount: number;
  postedCount: number;
}

export interface AccountOption {
  code: string;
  name: string;
  group: AccountGroup;
  normalBalance: NormalBalance;
  status: AccountStatus;
}

export interface DraftJournalLineInput {
  clientId: string;
  accountCode: string;
  debit: number | '';
  credit: number | '';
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
  lines: Array<{ accountCode: string; debit: number; credit: number }>;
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
}

export interface JournalTransactionValidation {
  isValid: boolean;
  totalDebit: number;
  totalCredit: number;
  errors: string[];
}
