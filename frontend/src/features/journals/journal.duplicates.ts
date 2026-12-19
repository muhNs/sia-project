import { decimalToMinor, minorToDecimal } from '../../shared/money';
import type { DraftJournalInput } from './types/journal.types';

function draftJournalFingerprint(transaction: DraftJournalInput): string | null {
  if (!transaction.transactionDate.trim() || !transaction.description.trim()) return null;

  try {
    const lines = transaction.lines.map((line) => ({
      accountCode: line.accountCode.trim().toUpperCase(),
      debit: minorToDecimal(decimalToMinor(line.debit || 0)),
      credit: minorToDecimal(decimalToMinor(line.credit || 0)),
    }));

    if (lines.length === 0 || lines.some((line) => !line.accountCode)) return null;
    if (!lines.some((line) => line.debit !== '0.00' || line.credit !== '0.00')) return null;

    lines.sort((left, right) =>
      left.accountCode.localeCompare(right.accountCode)
      || left.debit.localeCompare(right.debit)
      || left.credit.localeCompare(right.credit),
    );

    return JSON.stringify({
      transactionDate: transaction.transactionDate.trim(),
      description: transaction.description.trim().toLowerCase(),
      lines,
    });
  } catch {
    return null;
  }
}

/** Returns draft indexes that have the same journal content as another draft. */
export function findDuplicateDraftTransactionIndexes(transactions: DraftJournalInput[]): number[] {
  const indexesByFingerprint = new Map<string, number[]>();

  transactions.forEach((transaction, index) => {
    const fingerprint = draftJournalFingerprint(transaction);
    if (!fingerprint) return;
    const indexes = indexesByFingerprint.get(fingerprint) ?? [];
    indexes.push(index);
    indexesByFingerprint.set(fingerprint, indexes);
  });

  return [...indexesByFingerprint.values()]
    .filter((indexes) => indexes.length > 1)
    .flat();
}
