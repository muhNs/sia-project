import { csvCell, csvDocument, csvTextCell } from '@/shared/csv'
import { reportDecimal, type ReportDocumentData } from './reportPresentation'

export function reportCsv({ heading, title, period, branch, sections, totals, balanceStatus, mappingWarning }: ReportDocumentData): string {
  const rows = [
    [csvTextCell(heading)],
    ...(branch ? [[csvCell('Cabang'), csvTextCell(branch.code + ' · ' + branch.name)]] : []),
    [csvCell(title)],
    [csvCell(period)],
    [csvCell('Satuan'), csvCell('Rupiah')],
    [],
    ['Kode Akun', 'Nama Akun', 'Nominal'].map(csvCell),
  ]

  for (const section of sections) {
    if (section.title) rows.push([csvCell(section.title)])
    for (const row of section.rows) {
      rows.push([csvTextCell(row.code, true), csvTextCell(row.name), csvCell(reportDecimal(row.amountMinor))])
    }
    for (const amount of section.totals) {
      rows.push([csvCell(''), csvCell(amount.label), csvCell(reportDecimal(amount.amountMinor))])
    }
    rows.push([])
  }

  for (const { label, amountMinor } of totals) {
    rows.push([csvCell(''), csvCell(label), csvCell(reportDecimal(amountMinor))])
  }
  if (mappingWarning) rows.push([csvCell(''), csvCell(mappingWarning)])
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
