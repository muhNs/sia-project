export type AccountGroup = 'ASSET' | 'LIABILITY' | 'EQUITY' | 'REVENUE' | 'EXPENSE';
export type NormalBalance = 'DEBIT' | 'CREDIT';
export type AccountStatus = 'ACTIVE' | 'INACTIVE';
export interface Account {
  id: number; code: string; name: string; group: AccountGroup;
  normalBalance: NormalBalance; status: AccountStatus; createdAt: string; updatedAt: string;
}
