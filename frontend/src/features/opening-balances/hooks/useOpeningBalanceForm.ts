import { useCallback, useMemo, useState } from 'react';
import type {
  AccountGroup,
  OpeningBalanceAccount,
  OpeningBalanceFormRow,
  OpeningBalanceLineInput,
  OpeningBalanceSummary,
} from '../types/openingBalance.types';

export type OpeningBalanceGroupFilter = 'ALL' | Extract<AccountGroup, 'ASSET' | 'LIABILITY' | 'EQUITY'>;

const MAX_INTEGER_DIGITS = 17;

function normalizeRawAmount(value: string): string {
  const [whole = '', fraction] = value.split('.');
  const normalizedWhole = whole.replace(/^0+(?=\d)/, '') || '0';
  if (fraction === undefined || /^0{1,2}$/.test(fraction)) return normalizedWhole;
  return `${normalizedWhole}.${fraction.slice(0, 2)}`;
}

export function sanitizeAmountInput(value: string): string {
  const commaIndex = value.indexOf(',');
  const wholeSource = commaIndex >= 0 ? value.slice(0, commaIndex) : value;
  const whole = wholeSource.replace(/\D/g, '').slice(0, MAX_INTEGER_DIGITS);
  if (commaIndex < 0) return whole;

  const fraction = value.slice(commaIndex + 1).replace(/\D/g, '').slice(0, 2);
  return `${whole || '0'}.${fraction}`;
}

export function formatAmountInput(value: string): string {
  if (!value) return '';
  const [whole = '0', fraction] = value.split('.');
  const groupedWhole = whole.replace(/^0+(?=\d)/, '').replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  return fraction === undefined ? groupedWhole : `${groupedWhole},${fraction}`;
}

function apiAmountToRaw(value: string): string {
  if (!/^\d+(?:\.\d{1,2})?$/.test(value)) return '';
  return normalizeRawAmount(value);
}

function rawAmountToMinor(value: string): bigint {
  if (!value) return 0n;
  const [whole = '0', fraction = ''] = value.split('.');
  return BigInt(whole || '0') * 100n + BigInt(fraction.padEnd(2, '0') || '0');
}

function rawAmountToApi(value: string): string {
  const [whole = '0', fraction = ''] = (value || '0').split('.');
  return `${whole || '0'}.${fraction.padEnd(2, '0').slice(0, 2)}`;
}

export function hasOpeningAmount(value: string): boolean {
  return rawAmountToMinor(value) > 0n;
}

export function useOpeningBalanceForm(accounts: OpeningBalanceAccount[]) {
  const [amounts, setAmounts] = useState<Record<string, Pick<OpeningBalanceFormRow, 'debit' | 'credit'>>>({});
  const [search, setSearch] = useState('');
  const [group, setGroup] = useState<OpeningBalanceGroupFilter>('ALL');

  const rows = useMemo<OpeningBalanceFormRow[]>(() => accounts.map((account) => ({
    ...account,
    debit: amounts[account.code]?.debit ?? '',
    credit: amounts[account.code]?.credit ?? '',
  })), [accounts, amounts]);

  const visibleRows = useMemo(() => {
    const keyword = search.trim().toLowerCase();
    return rows.filter((row) =>
      (!keyword || `${row.code} ${row.name}`.toLowerCase().includes(keyword))
      && (group === 'ALL' || row.group === group),
    );
  }, [group, rows, search]);

  const summary: OpeningBalanceSummary = useMemo(() => {
    const totalDebit = rows.reduce((sum, row) => sum + rawAmountToMinor(row.debit), 0n);
    const totalCredit = rows.reduce((sum, row) => sum + rawAmountToMinor(row.credit), 0n);
    const difference = totalDebit - totalCredit;

    return {
      totalDebit,
      totalCredit,
      difference,
      isBalanced: totalDebit > 0n && totalDebit === totalCredit,
    };
  }, [rows]);

  const filledCount = useMemo(
    () => rows.filter((row) => hasOpeningAmount(row.debit) || hasOpeningAmount(row.credit)).length,
    [rows],
  );

  const updateRow = useCallback((accountCode: string, side: 'debit' | 'credit', value: string) => {
    const cleaned = sanitizeAmountInput(value);
    const hasValue = hasOpeningAmount(cleaned);
    setAmounts((current) => {
      const previous = current[accountCode] ?? { debit: '', credit: '' };
      return {
        ...current,
        [accountCode]: side === 'debit'
          ? { debit: cleaned, credit: hasValue ? '' : previous.credit }
          : { credit: cleaned, debit: hasValue ? '' : previous.debit },
      };
    });
  }, []);

  const loadLines = useCallback((lines: OpeningBalanceLineInput[]) => {
    setAmounts(Object.fromEntries(lines.map((line) => [line.accountCode, {
      debit: apiAmountToRaw(line.debit),
      credit: apiAmountToRaw(line.credit),
    }])));
  }, []);

  const reset = useCallback(() => {
    setAmounts({});
  }, []);

  const getPayloadLines = useCallback((): OpeningBalanceLineInput[] => rows
    .filter((row) => hasOpeningAmount(row.debit) || hasOpeningAmount(row.credit))
    .map((row) => ({
      accountCode: row.code,
      debit: rawAmountToApi(row.debit),
      credit: rawAmountToApi(row.credit),
    })), [rows]);

  return {
    rows,
    visibleRows,
    filledCount,
    search,
    setSearch,
    group,
    setGroup,
    summary,
    updateRow,
    loadLines,
    reset,
    getPayloadLines,
  };
}
