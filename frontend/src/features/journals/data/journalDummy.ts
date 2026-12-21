import type { AccountOption, Journal } from '../types/journal.types';

function dateBefore(days: number) {
  const date = new Date();
  date.setDate(date.getDate() - days);
  return [
    date.getFullYear(),
    String(date.getMonth() + 1).padStart(2, '0'),
    String(date.getDate()).padStart(2, '0'),
  ].join('-');
}

const timestamp = dateBefore(0) + 'T09:00:00';

export const journalDummyAccounts: AccountOption[] = [
  { code: '1101', name: 'Kas', group: 'ASSET', normalBalance: 'DEBIT', status: 'ACTIVE' },
  { code: '1102', name: 'Bank BCA', group: 'ASSET', normalBalance: 'DEBIT', status: 'ACTIVE' },
  { code: '1201', name: 'Piutang Usaha', group: 'ASSET', normalBalance: 'DEBIT', status: 'ACTIVE' },
  { code: '2101', name: 'Utang Usaha', group: 'LIABILITY', normalBalance: 'CREDIT', status: 'ACTIVE' },
  { code: '3101', name: 'Modal Pemilik', group: 'EQUITY', normalBalance: 'CREDIT', status: 'ACTIVE' },
  { code: '4101', name: 'Pendapatan Jasa', group: 'REVENUE', normalBalance: 'CREDIT', status: 'ACTIVE' },
  { code: '5101', name: 'Beban Administrasi Bank', group: 'EXPENSE', normalBalance: 'DEBIT', status: 'ACTIVE' },
  { code: '5102', name: 'Beban Listrik', group: 'EXPENSE', normalBalance: 'DEBIT', status: 'ACTIVE' },
  { code: '5103', name: 'Beban Internet', group: 'EXPENSE', normalBalance: 'DEBIT', status: 'ACTIVE' },
];

function line(id: number, accountCode: string, debit: number, credit: number) {
  const account = journalDummyAccounts.find(item => item.code === accountCode)!;
  return {
    id,
    accountCode,
    accountName: account.name,
    debit,
    credit,
  };
}

/** Small UI fixtures. No API, authentication, or persistent storage is involved. */
export function createJournalDummyData(): Journal[] {
  const common = { type: 'GENERAL' as const, createdBy: 2, createdByName: 'Akuntan Demo', createdAt: timestamp };
  return [
    {
      ...common, id: 29, transactionCode: 'TRX-00029',
      transactionDate: dateBefore(0), description: 'Pembayaran internet kantor',
      status: 'DRAFT', source: 'MANUAL',
      lines: [line(1, '5103', 450000, 0), line(2, '1102', 0, 450000)],
    },
    {
      ...common, id: 28, transactionCode: 'TRX-00028',
      transactionDate: dateBefore(1), description: 'Penerimaan pendapatan jasa desain',
      status: 'POSTED', source: 'MANUAL',
      lines: [line(1, '1102', 2000000, 0), line(2, '4101', 0, 2000000)],
    },
    {
      ...common, id: 27, transactionCode: 'TRX-00027',
      transactionDate: dateBefore(2), description: 'Pembayaran listrik dan internet',
      status: 'DRAFT', source: 'AI_AGENT',
      lines: [line(1, '5102', 575000, 0), line(2, '5103', 325000, 0), line(3, '1102', 0, 900000)],
    },
    {
      ...common, id: 26, transactionCode: 'TRX-00026',
      transactionDate: dateBefore(3), description: 'Pelunasan utang kepada pemasok',
      status: 'DRAFT', source: 'MANUAL',
      lines: [line(1, '2101', 1200000, 0), line(2, '1102', 0, 1200000)],
    },
    {
      ...common, id: 25, transactionCode: 'OPEN-00001', type: 'OPENING',
      transactionDate: dateBefore(4), description: 'Saldo awal kas dan modal',
      status: 'POSTED', source: 'MANUAL',
      lines: [line(1, '1101', 5000000, 0), line(2, '3101', 0, 5000000)],
    },
    {
      ...common, id: 24, transactionCode: 'TRX-00024',
      transactionDate: dateBefore(5), description: 'Biaya administrasi rekening bank',
      status: 'POSTED', source: 'AI_AGENT',
      lines: [line(1, '5101', 25000, 0), line(2, '1102', 0, 25000)],
    },
  ];
}
