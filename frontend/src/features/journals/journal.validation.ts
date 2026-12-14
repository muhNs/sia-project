import { addMinor, fromMinor, toMinor } from '../../shared/money';
import type {
  AccountOption,
  DraftJournalInput,
  JournalDraftPayload,
  JournalTransactionValidation,
} from './types/journal.types';

export function validateJournal(
  input: JournalDraftPayload | DraftJournalInput,
  accounts?: AccountOption[],
): JournalTransactionValidation {
  const errors: string[] = [];
  const debitAccountCodes = new Set<string>();
  const creditAccountCodes = new Set<string>();
  let debitMinor = 0;
  let creditMinor = 0;
  if (
    !/^\d{4}-\d{2}-\d{2}$/.test(input.transactionDate)
    || Number.isNaN(Date.parse(`${input.transactionDate}T00:00:00`))
    || new Date(`${input.transactionDate}T12:00:00Z`).toISOString().slice(0, 10) !== input.transactionDate
  ) errors.push('Tanggal transaksi tidak valid.');
  if (!input.description.trim()) errors.push('Deskripsi transaksi wajib diisi.');
  if (input.description.trim().length > 2_000) errors.push('Deskripsi transaksi maksimal 2.000 karakter.');
  if (input.lines.length < 2) errors.push('Minimal dua baris akun diperlukan.');
  if (input.lines.length > 200) errors.push('Maksimal 200 baris akun diperbolehkan.');
  input.lines.forEach((line, index) => {
    const accountCode = line.accountCode.trim();
    if (!accountCode) errors.push(`Baris ${index + 1}: akun wajib dipilih.`);
    if (accounts && !accounts.some(account => account.code === accountCode && account.status === 'ACTIVE')) {
      errors.push(`Baris ${index + 1}: akun tidak ditemukan atau nonaktif.`);
    }
    try {
      const debit = toMinor(line.debit === '' ? 0 : line.debit);
      const credit = toMinor(line.credit === '' ? 0 : line.credit);
      if (debit < 0 || credit < 0 || (debit > 0) === (credit > 0)) {
        errors.push(`Baris ${index + 1}: isi hanya satu sisi debit atau kredit positif.`);
      }
      if (accountCode && debit > 0) debitAccountCodes.add(accountCode);
      if (accountCode && credit > 0) creditAccountCodes.add(accountCode);
      debitMinor = addMinor(debitMinor, debit);
      creditMinor = addMinor(creditMinor, credit);
    } catch {
      errors.push(`Baris ${index + 1}: nominal harus angka valid, maksimal dua desimal, dan dalam batas aman.`);
    }
  });
  [...debitAccountCodes]
    .filter(accountCode => creditAccountCodes.has(accountCode))
    .forEach(accountCode => {
      errors.push(`Akun ${accountCode} tidak boleh digunakan pada sisi debit dan kredit dalam jurnal yang sama.`);
    });
  if (debitMinor <= 0 || debitMinor !== creditMinor) {
    errors.push('Total debit dan kredit harus positif dan sama persis.');
  }
  return {
    isValid: errors.length === 0,
    totalDebit: fromMinor(debitMinor),
    totalCredit: fromMinor(creditMinor),
    errors,
  };
}

export function localToday() {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
}
