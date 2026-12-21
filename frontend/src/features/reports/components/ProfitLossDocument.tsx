import { useId, useState, type Ref } from "react";
import { ChevronDown } from "lucide-react";
import {
  reportPercentage,
  reportRowKey,
  reportRupiah,
  type ReportDocumentData,
} from "../reportPresentation";
import type { ReportAmountMinor } from "../types/report.types";

interface ProfitLossDocumentProps {
  report: ReportDocumentData;
  documentRef: Ref<HTMLElement>;
  onShowPercentageChange: (show: boolean) => void;
}

const cellBorder = "border-b border-slate-200 px-3 sm:px-5";
const cell = cellBorder + " py-2.5 sm:py-3 print:py-1.5";
const groupLabel = "inline-flex min-h-11 items-center py-2 sm:min-h-12";
export function ProfitLossDocument({
  report,
  documentRef,
  onShowPercentageChange,
}: ProfitLossDocumentProps) {
  const id = useId();
  const [collapsedSections, setCollapsedSections] = useState(
    () => new Set<string>(),
  );
  const { percentageBase } = report;
  const showPercentage = percentageBase !== undefined;
  const columnCount = showPercentage ? 3 : 2;

  function toggleSection(key: string) {
    setCollapsedSections((current) => {
      const next = new Set(current);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  }

  function amounts(amountMinor: ReportAmountMinor | null) {
    return (
      <>
        <td className={cell + " whitespace-nowrap text-right tabular-nums"}>
          {reportRupiah(amountMinor).replace(/^Rp /, "")}
        </td>
        {percentageBase !== undefined && (
          <td className={cell + " whitespace-nowrap text-right tabular-nums"}>
            {reportPercentage(amountMinor, percentageBase) ?? "—"}
          </td>
        )}
      </>
    );
  }

  return (
    <article
      ref={documentRef}
      className="report-document mb-8 min-w-0 rounded-xl border border-[#e6eaf2] bg-white sm:mb-10 print:mb-0"
    >
      <fieldset className="flex flex-wrap items-center gap-x-6 gap-y-1 border-b border-slate-200 px-3 py-2 text-sm text-slate-700 sm:px-5 print:hidden">
        <legend className="sr-only">Tampilan laporan</legend>
        <label
          htmlFor={id + "-percentage"}
          className="inline-flex min-h-8 cursor-pointer items-center gap-2"
        >
          <input
            id={id + "-percentage"}
            type="checkbox"
            checked={showPercentage}
            onChange={(event) => onShowPercentageChange(event.target.checked)}
            className="size-4 shrink-0 accent-indigo-600"
          />
          Tampilkan persentase
        </label>
      </fieldset>

      <header className="space-y-1 border-b border-slate-200 px-4 py-4 text-center">
        <p className="text-sm font-semibold tracking-wide text-slate-600">
          {report.heading}
        </p>
        <h3 className="text-xl font-bold tracking-tight text-slate-900">
          {report.title}
        </h3>
        <p className="text-xs text-slate-500">{report.period}</p>
        {report.branch && (
          <p className="text-sm text-slate-600">
            Kode cabang {report.branch.code}
          </p>
        )}
        {report.mappingWarning && (
          <p className="hidden text-xs print:block">{report.mappingWarning}</p>
        )}
      </header>

      <div
        role="region"
        aria-labelledby={id + "-caption"}
        tabIndex={0}
        className="overflow-x-auto focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-indigo-600"
      >
        <table className="w-full border-separate border-spacing-0 text-left text-[13px] text-slate-800">
          <caption id={id + "-caption"} className="sr-only">
            {report.title} · {report.period}
          </caption>
          <thead className="bg-slate-100 text-[10px] uppercase tracking-wide text-slate-500">
            <tr>
              <th scope="col" className={cell + " min-w-32 font-medium"}>
                Nama akun
              </th>
              <th
                scope="col"
                className={cell + " whitespace-nowrap text-right font-medium"}
              >
                Nominal (Rp)
              </th>
              {showPercentage && (
                <th
                  scope="col"
                  className={cell + " whitespace-nowrap text-right font-medium"}
                  title="Persentase dari Total Pendapatan"
                >
                  % Pendapatan
                </th>
              )}
            </tr>
          </thead>
          {report.sections.map((section, index) => {
            const expanded = !collapsedSections.has(section.key);
            return (
              <tbody key={section.key}>
                {index > 0 && section.title && (
                  <tr aria-hidden="true" className="break-after-avoid">
                    <td colSpan={columnCount} className="h-5" />
                  </tr>
                )}
                {section.title && (
                  <tr className="bg-slate-50">
                    <th
                      scope="rowgroup"
                      colSpan={columnCount}
                      className={
                        cellBorder +
                        " font-semibold tracking-wide text-slate-700 uppercase print:py-1.5"
                      }
                    >
                      {section.rows.length > 0 ? (
                        <>
                          <button
                            type="button"
                            aria-expanded={expanded}
                            onClick={() => toggleSection(section.key)}
                            className={
                              groupLabel +
                              " gap-2 text-left uppercase hover:text-indigo-700 print:hidden"
                            }
                          >
                            <ChevronDown
                              size={16}
                              aria-hidden="true"
                              className={
                                expanded ? "shrink-0" : "shrink-0 -rotate-90"
                              }
                            />
                            {section.title}
                          </button>
                          <span className="hidden print:inline">
                            {section.title}
                          </span>
                        </>
                      ) : (
                        <span
                          className={groupLabel + " print:min-h-0 print:py-0"}
                        >
                          {section.title}
                        </span>
                      )}
                    </th>
                  </tr>
                )}
                {section.rows.map((row) => (
                  <tr
                    key={reportRowKey(row)}
                    className={
                      expanded
                        ? "group hover:bg-slate-50"
                        : "hidden print:table-row"
                    }
                  >
                    <th
                      scope="row"
                      className={
                        cell +
                        " sticky left-0 bg-white font-normal group-hover:bg-slate-50 print:static"
                      }
                    >
                      <span className="block pl-3 sm:pl-5">
                        {row.name}
                        {row.code !== null && (
                          <>
                            {" "}
                            <span className="text-slate-500 tabular-nums">
                              {row.code}
                            </span>
                          </>
                        )}
                      </span>
                    </th>
                    {amounts(row.amountMinor)}
                  </tr>
                ))}
                {section.totals.map((total) => (
                  <tr
                    key={total.label}
                    className={
                      "font-semibold " +
                      (section.title
                        ? "bg-blue-50"
                        : "bg-blue-100 text-[#10152f]")
                    }
                  >
                    <th
                      scope="row"
                      className={cell + (section.title ? " pl-6 sm:pl-10" : "")}
                    >
                      {total.label}
                    </th>
                    {amounts(total.amountMinor)}
                  </tr>
                ))}
              </tbody>
            );
          })}
          <tfoot>
            {report.totals.map((total) => {
              const background = total.amountMinor != null && total.amountMinor < 0
                ? "bg-rose-100 text-rose-950"
                : "bg-emerald-100 text-emerald-950";
              return (
                <tr key={total.label} className={background + " font-bold"}>
                  <th scope="row" className={cell}>
                    {total.label}
                  </th>
                  {amounts(total.amountMinor)}
                </tr>
              );
            })}
          </tfoot>
        </table>
      </div>
    </article>
  );
}
