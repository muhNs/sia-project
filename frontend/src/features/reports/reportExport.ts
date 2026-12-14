import { csvCell, csvDocument, csvTextCell } from '@/shared/csv'
import { reportDecimal, reportGroupLabel, type ReportDocumentData } from './reportPresentation'

export function reportCsv({ entity, title, period, sections, totals, balanceStatus }: ReportDocumentData): string {
  const rows = [
    [csvTextCell(entity)],
    [csvCell(title)],
    [csvCell(period)],
    [csvCell('Satuan'), csvCell('Rupiah')],
    [],
    ['Kode Akun', 'Nama Akun', 'Nominal'].map(csvCell),
  ]

  for (const section of sections) {
    rows.push([csvCell(section.title)])
    for (const row of section.rows) {
      rows.push([csvTextCell(row.code, true), csvTextCell(row.name), csvCell(reportDecimal(row.amountMinor))])
    }
    for (const subtotal of section.subtotals) {
      rows.push([csvCell(''), csvCell(`Subtotal ${reportGroupLabel(subtotal.reportGroup)}`), csvCell(reportDecimal(subtotal.amountMinor))])
    }
    for (const amount of [...(section.adjustments ?? []), section.total]) {
      rows.push([csvCell(''), csvCell(amount.label), csvCell(reportDecimal(amount.amountMinor))])
    }
    rows.push([])
  }

  for (const { label, amountMinor } of totals) {
    rows.push([csvCell(''), csvCell(label), csvCell(reportDecimal(amountMinor))])
  }
  if (balanceStatus) rows.push([csvCell(''), csvCell('Status Neraca'), csvCell(balanceStatus)])

  return csvDocument(rows)
}

export function printReport(element: HTMLElement | null) {
  if (!element) throw new Error('Dokumen laporan belum tersedia.')

  const root = document.createElement('div')
  root.className = 'accounting-print-root'
  root.append(element.cloneNode(true))
  document.body.append(root)

  function cleanup() {
    root.remove()
    window.removeEventListener('afterprint', cleanup)
  }
  window.addEventListener('afterprint', cleanup, { once: true })
  try {
    window.print()
  } catch (error) {
    cleanup()
    throw error
  }
}
