import type { Account } from '../types/account';
import type { User } from '../../features/users/types/user.types';
export interface StoredJournalLine { id: number; accountId: number; debitMinor: number; creditMinor: number }
export interface StoredJournal {
  id: number; transactionCode: string; transactionDate: string; description: string;
  type: 'GENERAL' | 'OPENING'; source: 'MANUAL' | 'AI_AGENT'; status: 'DRAFT' | 'POSTED';
  createdBy: number; createdAt: string; lines: StoredJournalLine[];
  proposalId?: string; proposalVersion?: number;
}
export interface MockDatabase { version: 1; accounts: Account[]; users: User[]; journals: StoredJournal[]; operations: Record<string, number[]> }
export const STORE_KEY = 'script-accounting-db-v1';
const now = new Date().toISOString();
export function createSeedDatabase(): MockDatabase {
  const accountData: Array<[string, string, Account['group'], Account['normalBalance']]> = [
    ['1101','Kas','ASSET','DEBIT'], ['1102','Bank BCA','ASSET','DEBIT'], ['1201','Piutang Usaha','ASSET','DEBIT'], ['1501','Peralatan Kantor','ASSET','DEBIT'],
    ['2101','Utang Usaha','LIABILITY','CREDIT'], ['3101','Modal','EQUITY','CREDIT'], ['4101','Pendapatan Jasa','REVENUE','CREDIT'],
    ['5101','Beban Administrasi','EXPENSE','DEBIT'], ['5102','Beban Listrik','EXPENSE','DEBIT'], ['5103','Beban Internet','EXPENSE','DEBIT'],
  ];
  return {
    version: 1,
    accounts: accountData.map(([code,name,group,normalBalance],index) => ({id:index+1,code,name,group,normalBalance,status:'ACTIVE',createdAt:now,updatedAt:now})),
    users: [
      {id:1,name:'Administrator Demo',email:'admin@example.com',role:'ADMIN',status:'ACTIVE',createdAt:now,updatedAt:now},
      {id:2,name:'Akuntan Demo',email:'accountant@example.com',role:'ACCOUNTANT',status:'ACTIVE',createdAt:now,updatedAt:now},
    ],
    journals: [], operations: {},
  };
}
let memory: MockDatabase | null = null;
export function readStore(): MockDatabase {
  if (typeof localStorage === 'undefined') return structuredClone(memory ??= createSeedDatabase());
  const raw = localStorage.getItem(STORE_KEY);
  if (!raw) {
    const db = createSeedDatabase();
    localStorage.setItem(STORE_KEY, JSON.stringify(db));
    return db;
  }
  const parsed = JSON.parse(raw) as MockDatabase;
  if (parsed.version !== 1 || !Array.isArray(parsed.accounts) || !Array.isArray(parsed.users) || !Array.isArray(parsed.journals)) throw new Error('Penyimpanan simulasi tidak valid. Cadangkan data sebelum mereset mode demo.');
  if (!parsed.accounts.some(account => account.code === '1501')) {
    const timestamp = new Date().toISOString();
    parsed.accounts.push({
      id: Math.max(0, ...parsed.accounts.map(account => account.id)) + 1,
      code: '1501',
      name: 'Peralatan Kantor',
      group: 'ASSET',
      normalBalance: 'DEBIT',
      status: 'ACTIVE',
      createdAt: timestamp,
      updatedAt: timestamp,
    });
    localStorage.setItem(STORE_KEY, JSON.stringify(parsed));
  }
  return parsed;
}
export function transactStore<T>(change: (draft: MockDatabase) => T): T {
  const draft = structuredClone(readStore());
  const result = change(draft);
  const serialized = JSON.stringify(draft);
  if (typeof localStorage === 'undefined') memory = draft;
  else localStorage.setItem(STORE_KEY, serialized);
  if (typeof window !== 'undefined') window.dispatchEvent(new Event('accounting-store-changed'));
  return structuredClone(result);
}
export function resetMockStore(database = createSeedDatabase()) {
  if (typeof localStorage === 'undefined') memory = structuredClone(database);
  else localStorage.setItem(STORE_KEY, JSON.stringify(database));
}
