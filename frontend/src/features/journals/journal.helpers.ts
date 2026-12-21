import { decimalToMinor, localDate, minorToDecimal } from '@/shared/money';
import { formatLedgerCurrency } from '@/features/ledger/ledger.format';
import type { DraftJournalInput, Journal, JournalListQuery } from './types/journal.types';

export const journalNumber = { format: (value: string | number | bigint) =>
  formatLedgerCurrency(typeof value === 'bigint' ? minorToDecimal(value) : String(value)).replace(/^Rp /, '') };
const journalDate = new Intl.DateTimeFormat('id-ID', {
  day: '2-digit', month: 'short', year: 'numeric',
});
const periodDate = new Intl.DateTimeFormat('id-ID', {
  day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC',
});

export function formatJournalDate(value: string) {
  return journalDate.format(new Date(value + 'T12:00:00'));
}

export function defaultJournalPeriod() {
  const dateTo = localDate();
  return { dateFrom: `${dateTo.slice(0, 7)}-01`, dateTo };
}

export function formatJournalPeriod(dateFrom: string, dateTo: string): string {
  const start = dateFrom ? new Date(`${dateFrom}T00:00:00Z`) : null;
  const end = dateTo ? new Date(`${dateTo}T00:00:00Z`) : null;
  if (Number.isNaN(start?.getTime()) || Number.isNaN(end?.getTime())) return '—';
  if (start && end) return periodDate.formatRange(start, end);
  if (start) return `Mulai ${periodDate.format(start)}`;
  if (end) return `Sampai ${periodDate.format(end)}`;
  return 'Semua periode';
}

export function getJournalTotals(journal: Journal) {
  return {
    debit: journal.lines.reduce((sum, line) => sum + decimalToMinor(line.debit), 0n),
    credit: journal.lines.reduce((sum, line) => sum + decimalToMinor(line.credit), 0n),
  };
}

export function getPostedJournalTotals(journals: readonly Journal[]) {
  const total = { debit: 0n, credit: 0n };
  for (const journal of journals) {
    if (journal.status === 'POSTED') {
      const amounts = getJournalTotals(journal);
      total.debit += amounts.debit;
      total.credit += amounts.credit;
    }
  }
  return total;
}

export function filterPreviewJournals(journals: Journal[], query: JournalListQuery) {
  const keyword = query.search.trim().toLowerCase();
  return journals.filter(journal =>
    (!query.dateFrom || journal.transactionDate >= query.dateFrom)
    && (!query.dateTo || journal.transactionDate <= query.dateTo)
    && (!query.status || journal.status === query.status)
    && (!query.source || journal.source === query.source)
    && (!query.accountCode || journal.lines.some(line => line.accountCode === query.accountCode))
    && (!keyword || [
      journal.transactionCode, journal.description,
      ...journal.lines.flatMap(line => [line.accountCode, line.accountName]),
    ].some(value => value.toLowerCase().includes(keyword))),
  ).sort((a, b) => b.transactionDate.localeCompare(a.transactionDate) || b.id - a.id);
}

export function draftFromJournal(journal: Journal): DraftJournalInput {
  return {
    clientId: String(journal.id),
    transactionCode: journal.transactionCode,
    transactionDate: journal.transactionDate,
    description: journal.description,
    lines: journal.lines.map(line => ({
      clientId: String(line.id),
      accountCode: line.accountCode,
      debit: decimalToMinor(line.debit) ? line.debit : '',
      credit: decimalToMinor(line.credit) ? line.credit : '',
    })),
  };
}

export function previewJournalsToCsv(journals: Journal[]) {
  const escape = (value: string | number) => {
    // Quote CSV cells, including commas/newlines, and keep text safe in Excel.
    const text = typeof value === 'string' && /^[=+\-@\t\r]/.test(value)
      ? "'" + value : String(value);
    return '"' + text.replace(/"/g, '""') + '"';
  };
  const rows: (string | number)[][] = [[
    'Tanggal', 'Kode Transaksi', 'Deskripsi', 'Kode Akun', 'Nama Akun',
    'Debit', 'Kredit', 'Status', 'Sumber', 'Jenis',
  ]];
  journals.forEach(journal => journal.lines.forEach(line => rows.push([
    journal.transactionDate, journal.transactionCode, journal.description,
    line.accountCode, line.accountName, line.debit, line.credit, journal.status,
    journal.source === 'AI_AGENT' ? 'AI Agent' : 'Manual',
    journal.type === 'OPENING' ? 'Saldo Awal' : 'Umum',
  ])));
  return '\uFEFF' + rows.map(row => row.map(escape).join(',')).join('\r\n');
}
