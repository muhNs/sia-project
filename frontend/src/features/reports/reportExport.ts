import { csvCell, csvDocument, csvTextCell } from '@/shared/csv'
import { reportDecimal, reportPercentage, type ReportDocumentData } from './reportPresentation'
import type { ReportAmountMinor } from './types/report.types'

export function reportCsv({ heading, title, period, branch, sections, totals, balanceStatus, mappingWarning, percentageBase }: ReportDocumentData): string {
  const columns = ['Kode Akun', 'Nama Akun', 'Nominal']
  if (percentageBase !== undefined) columns.push('% Pendapatan')

  function amountCells(amountMinor: ReportAmountMinor | null) {
    const cells = [csvCell(reportDecimal(amountMinor))]
    if (percentageBase !== undefined) cells.push(csvCell(reportPercentage(amountMinor, percentageBase)))
    return cells
  }

  const rows = [
    [csvTextCell(heading)],
    ...(branch ? [[csvCell('Cabang'), csvTextCell(branch.code + ' · ' + branch.name)]] : []),
    [csvCell(title)],
    [csvCell(period)],
    [csvCell('Satuan'), csvCell('Rupiah')],
    [],
    columns.map(csvCell),
  ]

  for (const section of sections) {
    if (section.categoryHeading) rows.push([csvCell(section.categoryHeading)])
    if (section.title) rows.push([csvCell(section.title)])
    for (const row of section.rows) {
      rows.push([csvTextCell(row.code, true), csvTextCell(row.name), ...amountCells(row.amountMinor)])
    }
    for (const amount of section.totals) {
      rows.push([csvCell(''), csvCell(amount.label), ...amountCells(amount.amountMinor)])
    }
    rows.push([])
  }

  for (const { label, amountMinor } of totals) {
    rows.push([csvCell(''), csvCell(label), ...amountCells(amountMinor)])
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
