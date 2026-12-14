/** Quote a CSV cell without changing decimal strings supplied by the API. */
export function csvCell(value: unknown): string {
  return `"${String(value ?? '').replace(/"/g, '""')}"`;
}

/** Protect spreadsheet text from formulas; optionally preserve identifiers as text. */
export function csvTextCell(value: unknown, preserveText = false): string {
  const text = String(value ?? '');
  // Include control prefixes because spreadsheet importers may discard them first.
  // eslint-disable-next-line no-control-regex
  const unsafe = /^[\s\u0000-\u001f]*[=+\-@＝＋－＠]|^[\t\r\n]/u.test(text);
  return csvCell(text && (preserveText || unsafe) ? `'${text}` : text);
}

/** Cells are already escaped. Match Journal exports: UTF-8 BOM, comma, CRLF. */
export function csvDocument(rows: readonly (readonly string[])[]): string {
  return `\uFEFF${rows.map((row) => row.join(',')).join('\r\n')}`;
}

export function downloadCsv(csv: string, filename: string): void {
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8;' }));
  const link = document.createElement('a');
  try {
    link.href = url;
    link.download = filename;
    document.body.append(link);
    link.click();
  } finally {
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 0);
  }
}
