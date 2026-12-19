// API amounts use decimal strings. Aggregate in integer hundredths of rupiah.
export function decimalToMinor(value: string | number): bigint {
  const match = /^(-?)(\d+)(?:\.(\d{1,2}))?$/.exec(String(value).trim());
  if (!match) throw new Error('Nominal harus memiliki maksimal dua angka desimal.');
  const [, sign, whole, fraction = ''] = match;
  const minor = BigInt(whole) * 100n + BigInt(fraction.padEnd(2, '0'));
  return sign ? -minor : minor;
}

export function minorToDecimal(value: bigint | number): string {
  const minor = BigInt(value);
  const digits = (minor < 0n ? -minor : minor).toString().padStart(3, '0');
  return (minor < 0n ? '-' : '') + digits.slice(0, -2) + '.' + digits.slice(-2);
}

export function toMinor(value: number | string): number {
  const text = String(value).trim();
  if (!/^\d+(\.\d{1,2})?$/.test(text)) throw new Error('Nominal harus berupa angka nonnegatif dengan maksimal dua desimal.');
  const [whole, decimals = ''] = text.split('.');
  const minor = BigInt(whole) * 100n + BigInt(decimals.padEnd(2, '0'));
  if (minor > BigInt(Number.MAX_SAFE_INTEGER)) throw new Error('Nominal melebihi batas aman.');
  return Number(minor);
}
export function addMinor(...values: number[]): number {
  let result = 0;
  for (const value of values) {
    if (!Number.isSafeInteger(value) || !Number.isSafeInteger(result + value)) throw new Error('Total nominal melebihi batas aman.');
    result += value;
  }
  return result;
}
export function fromMinor(value: number): number {
  if (!Number.isSafeInteger(value)) throw new Error('Nominal tersimpan tidak valid.');
  return value / 100;
}
export function localDate(now = new Date()): string {
  const parts = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Jakarta', year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(now);
  return ['year', 'month', 'day'].map((type) => parts.find((part) => part.type === type)?.value).join('-');
}
