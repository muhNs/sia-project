import type { OpeningBalanceLineInput } from './types/openingBalance.types';

function parseRow(row: string, delimiter: string): string[] {
  const values: string[] = [];
  let value = '';
  let quoted = false;

  for (let index = 0; index < row.length; index += 1) {
    const character = row[index];
    if (character === '"' && quoted && row[index + 1] === '"') {
      value += '"';
      index += 1;
    } else if (character === '"') {
      quoted = !quoted;
    } else if (character === delimiter && !quoted) {
      values.push(value.trim());
      value = '';
    } else {
      value += character;
    }
  }

  values.push(value.trim());
  return values;
}

function headerKey(value: string): string {
  return value.replace(/^\uFEFF/, '').toLowerCase().replace(/[^a-z]/g, '');
}

function amountToMinor(value: string): bigint {
  const [whole = '0', fraction = ''] = value.split('.');
  return BigInt(whole) * 100n + BigInt(fraction.padEnd(2, '0'));
}

function normalizeAmount(value: string, rowNumber: number): string {
  let cleaned = value.trim().replace(/\s/g, '').replace(/^rp/i, '');
  if (!cleaned) return '0.00';

  if (cleaned.includes(',')) {
    cleaned = cleaned.replace(/\./g, '').replace(',', '.');
  } else if (/^\d{1,3}(?:\.\d{3})+$/.test(cleaned)) {
    cleaned = cleaned.replace(/\./g, '');
  }

  if (!/^(?:0|[1-9]\d{0,16})(?:\.\d{1,2})?$/.test(cleaned)) {
    throw new Error(`Nominal pada baris ${rowNumber} tidak valid.`);
  }

  const [whole, fraction = ''] = cleaned.split('.');
  return `${whole}.${fraction.padEnd(2, '0')}`;
}

export function parseOpeningBalanceCsv(
  content: string,
  validAccountCodes: ReadonlySet<string>,
): OpeningBalanceLineInput[] {
  const rows = content.split(/\r?\n/).filter((row) => row.trim());
  if (rows.length < 2) throw new Error('CSV harus memiliki header dan minimal satu baris data.');

  const delimiter = rows[0].includes(';') ? ';' : ',';
  const headers = parseRow(rows[0], delimiter).map(headerKey);
  const accountIndex = headers.findIndex((header) => ['accountcode', 'kodeakun', 'kode'].includes(header));
  const debitIndex = headers.indexOf('debit');
  const creditIndex = headers.findIndex((header) => ['credit', 'kredit'].includes(header));
  if (accountIndex < 0 || debitIndex < 0 || creditIndex < 0) {
    throw new Error('Header CSV wajib memuat accountCode/kodeAkun, debit, dan credit/kredit.');
  }

  const seen = new Set<string>();
  const lines: OpeningBalanceLineInput[] = [];
  for (let index = 1; index < rows.length; index += 1) {
    const rowNumber = index + 1;
    const values = parseRow(rows[index], delimiter);
    const accountCode = values[accountIndex]?.trim() ?? '';
    if (!accountCode) continue;
    if (!validAccountCodes.has(accountCode)) throw new Error(`Kode akun ${accountCode} pada baris ${rowNumber} tidak tersedia di CoA aktif.`);
    if (seen.has(accountCode)) throw new Error(`Kode akun ${accountCode} muncul lebih dari sekali di CSV.`);

    const debit = normalizeAmount(values[debitIndex] ?? '', rowNumber);
    const credit = normalizeAmount(values[creditIndex] ?? '', rowNumber);
    const debitMinor = amountToMinor(debit);
    const creditMinor = amountToMinor(credit);
    if (debitMinor > 0n && creditMinor > 0n) throw new Error(`Baris ${rowNumber} mengisi debit dan kredit sekaligus.`);
    if (debitMinor === 0n && creditMinor === 0n) continue;

    seen.add(accountCode);
    lines.push({ accountCode, debit, credit });
  }

  if (!lines.length) throw new Error('CSV tidak memiliki nominal saldo awal yang dapat diimpor.');
  return lines;
}
