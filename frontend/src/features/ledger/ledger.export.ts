import { csvCell, csvDocument, csvTextCell } from '@/shared/csv';
import type { LedgerExportResponse } from './types/ledger.types';

export function ledgerToCsv(ledger: LedgerExportResponse): string {
  const header = [
    'Kode Akun', 'Nama Akun', 'Tanggal', 'Kode Jurnal', 'Deskripsi',
    'Debit', 'Kredit', 'Saldo Berjalan', 'Posisi Saldo',
  ];
  return csvDocument([
    ...(ledger.branch ? [[csvCell('Cabang'), csvTextCell(ledger.branch.code, true), csvTextCell(ledger.branch.name)]] : []),
    [csvCell('Periode'), csvCell(ledger.period.dateFrom), csvCell(ledger.period.dateTo)],
    ['Saldo awal', ledger.summary.openingBalance, ledger.summary.openingBalanceSide].map(csvCell),
    ['Total debit', ledger.summary.totalDebit].map(csvCell),
    ['Total kredit', ledger.summary.totalCredit].map(csvCell),
    ['Saldo akhir', ledger.summary.closingBalance, ledger.summary.closingBalanceSide].map(csvCell),
    [],
    header.map(csvCell),
    ...ledger.entries.map((entry) => [
      csvTextCell(ledger.account.code, true),
      csvTextCell(ledger.account.name),
      csvTextCell(entry.transactionDate),
      csvTextCell(entry.journalCode),
      csvTextCell(entry.description),
      csvCell(entry.debit),
      csvCell(entry.credit),
      csvCell(entry.runningBalance),
      csvTextCell(entry.runningBalanceSide),
    ]),
  ]);
}

export function ledgerCsvFilename(ledger: LedgerExportResponse): string {
  const safeCode = ledger.account.code.replace(/[^a-z0-9_-]/gi, '_');
  const branch = ledger.branch ? ledger.branch.code.replace(/[^a-z0-9_-]/gi, '_') + '_' : '';
  return `buku-besar_${branch}${safeCode}_${ledger.period.dateFrom}_${ledger.period.dateTo}.csv`;
}
