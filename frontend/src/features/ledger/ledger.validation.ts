import type { LedgerFilters } from './types/ledger.types';

function isDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value) || value.startsWith('0000')) return false;
  const timestamp = Date.parse(`${value}T00:00:00Z`);
  return Number.isFinite(timestamp) && new Date(timestamp).toISOString().slice(0, 10) === value;
}

export function getLedgerFilterError(filters: Pick<LedgerFilters, 'accountCode' | 'dateFrom' | 'dateTo'>): string {
  if (!filters.accountCode.trim()) return 'Pilih akun terlebih dahulu.';
  if (filters.accountCode.length > 20) return 'Kode akun maksimal 20 karakter.';
  if (!isDate(filters.dateFrom) || !isDate(filters.dateTo)) return 'Periode buku besar tidak valid.';
  if (filters.dateFrom > filters.dateTo) return 'Tanggal akhir harus sama dengan atau setelah tanggal awal.';
  return '';
}
