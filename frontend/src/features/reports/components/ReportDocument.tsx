import { useId, type Ref } from 'react'
import { reportRowKey, reportRupiah, type ReportDocumentData } from '../reportPresentation'

interface ReportDocumentProps {
  report: ReportDocumentData
  documentRef: Ref<HTMLElement>
}

export function ReportDocument({ report, documentRef }: ReportDocumentProps) {
  const captionId = useId()
  const { heading, title, period, branch, sections, totals, balanceStatus, mappingWarning } = report

  return (
    <article ref={documentRef} className="report-document min-w-0 rounded-xl border border-[#e6eaf2] bg-white px-4 py-7 sm:px-10 sm:py-9">
      <header className="mb-7 space-y-2 border-b border-slate-200 pb-6 text-center">
        <p className="text-sm font-semibold tracking-wide text-slate-600">{heading}</p>
        {branch && <p className="text-sm text-slate-600">Kode cabang {branch.code}</p>}
        <h2 className="text-xl font-bold tracking-tight text-slate-900">{title}</h2>
        <p className="text-xs text-slate-500">{period}</p>
        <p className="text-xs text-slate-500">Disajikan dalam Rupiah (IDR)</p>
        {mappingWarning && <p className="hidden text-xs print:block">{mappingWarning}</p>}
      </header>

      <div role="region" aria-labelledby={captionId} tabIndex={0} className="overflow-x-auto focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-indigo-600">
        <table className="w-full min-w-[360px] text-left text-[13px]">
          <caption id={captionId} className="sr-only">{title} · {period}</caption>
          <thead>
            <tr className="border-b border-slate-200 text-[10px] uppercase tracking-wide text-slate-500">
              <th scope="col" className="w-20 py-3 font-medium">Kode</th>
              <th scope="col" className="py-3 font-medium">Nama akun</th>
              <th scope="col" className="py-3 text-right font-medium">Nominal (Rp)</th>
            </tr>
          </thead>
          {sections.map((section, index) => (
            <tbody key={section.key}>
              {index > 0 && section.title && (
                <tr aria-hidden="true" className="break-after-avoid"><td colSpan={3} className="h-5" /></tr>
              )}
              {section.categoryHeading && (
                <tr className="break-after-avoid">
                  <th scope="rowgroup" colSpan={3} className="px-2 pb-2 font-bold uppercase tracking-wide text-slate-900">
                    {section.categoryHeading}
                  </th>
                </tr>
              )}
              {section.title && <tr className="bg-slate-50">
                <th scope="rowgroup" colSpan={3} className="px-2 py-3 font-semibold uppercase tracking-wide text-slate-700">
                  {section.title}
                </th>
              </tr>}
              {section.rows.map(row => (
                <tr key={reportRowKey(row)} className="border-b border-slate-50">
                  <td className="py-3 text-slate-500">{row.code}</td>
                  <th scope="row" className="py-3 pr-3 font-normal text-slate-600">{row.name}</th>
                  <td className="whitespace-nowrap py-3 text-right tabular-nums text-slate-800">{reportRupiah(row.amountMinor)}</td>
                </tr>
              ))}
              {section.totals.map(({ label, amountMinor }) => (
                <tr key={label} className="border-t border-slate-200 font-semibold text-slate-800">
                  <th scope="row" colSpan={2} className="py-3">{label}</th>
                  <td className="whitespace-nowrap py-3 text-right tabular-nums">{reportRupiah(amountMinor)}</td>
                </tr>
              ))}
            </tbody>
          ))}
          <tfoot>
            {totals.map(({ label, amountMinor }) => (
              <tr key={label} className="border-t-2 border-blue-200 bg-blue-50/50 font-bold text-slate-900">
                <th scope="row" colSpan={2} className="px-2 py-4">{label}</th>
                <td className="whitespace-nowrap px-2 py-4 text-right tabular-nums">{reportRupiah(amountMinor)}</td>
              </tr>
            ))}
          </tfoot>
        </table>
      </div>

      {balanceStatus && (
        <footer className="mt-7 hidden border-t border-slate-100 pt-4 text-xs text-slate-700 print:block">
          Status neraca · {balanceStatus}
        </footer>
      )}
    </article>
  )
}
