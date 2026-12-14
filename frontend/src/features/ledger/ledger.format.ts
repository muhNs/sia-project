import type { BalanceSide } from './types/ledger.types';

const DECIMAL_PATTERN = /^(-?)(\d+)(?:\.(\d{1,2}))?$/;

export function isZeroDecimal(value: string) {
  const match = value.trim().match(DECIMAL_PATTERN);
  return Boolean(match && /^0+$/.test(match[2]) && !/[1-9]/.test(match[3] ?? ''));
}

export function formatLedgerCurrency(value: string, dashForZero = false) {
  const match = value.trim().match(DECIMAL_PATTERN);
  if (!match) return value;
  if (dashForZero && isZeroDecimal(value)) return '—';

  const [, sign, integerPart, fractionPart = ''] = match;
  const normalizedInteger = integerPart.replace(/^0+(?=\d)/, '');
  const groupedInteger = normalizedInteger.replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  const fraction = fractionPart.padEnd(2, '0');
  const decimal = fraction === '00' ? '' : `,${fraction}`;

  return `Rp ${sign}${groupedInteger}${decimal}`;
}

export function balanceSideLabel(side: BalanceSide) {
  if (side === 'DEBIT') return 'Debit';
  if (side === 'CREDIT') return 'Kredit';
  return 'Nihil';
}
