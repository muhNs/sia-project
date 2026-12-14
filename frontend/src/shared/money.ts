// All stored/aggregated monetary values are integer hundredths of rupiah.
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
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
}
