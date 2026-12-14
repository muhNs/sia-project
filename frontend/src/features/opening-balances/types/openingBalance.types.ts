export type NormalBalance = 'DEBIT' | 'CREDIT';
export type AccountGroup = 'ASSET' | 'LIABILITY' | 'EQUITY' | 'REVENUE' | 'EXPENSE';
export type OpeningBalanceStatus = 'DRAFT' | 'POSTED';

export interface OpeningBalanceAccount {
  id: string;
  code: string;
  name: string;
  group: AccountGroup;
  normalBalance: NormalBalance;
  status: 'ACTIVE';
}

export interface OpeningBalanceLineInput {
  accountCode: string;
  debit: string;
  credit: string;
}

export interface OpeningBalanceDraftPayload {
  openingDate: string;
  description: string;
  lines: OpeningBalanceLineInput[];
}

export interface OpeningBalanceLine extends OpeningBalanceLineInput {
  lineNo: number;
  accountName: string;
}

export interface OpeningBalance {
  journalId: number;
  transactionCode: string;
  type: 'OPENING';
  status: OpeningBalanceStatus;
  openingDate: string;
  description: string;
  totalDebit: string;
  totalCredit: string;
  lines: OpeningBalanceLine[];
}

export type OpeningBalanceSavedDraft = OpeningBalance & { status: 'DRAFT' };

export interface OpeningBalanceFormRow extends OpeningBalanceAccount {
  debit: string;
  credit: string;
}

export interface OpeningBalanceSummary {
  totalDebit: bigint;
  totalCredit: bigint;
  difference: bigint;
  isBalanced: boolean;
}
