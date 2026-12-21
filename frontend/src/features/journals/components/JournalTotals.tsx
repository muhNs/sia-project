import { formatJournalPeriod, journalNumber } from '../journal.helpers';
import type { JournalSummary } from '../types/journal.types';

interface JournalTotalsProps {
  dateFrom: string;
  dateTo: string;
  summary?: JournalSummary;
}

export function JournalTotals({ dateFrom, dateTo, summary }: JournalTotalsProps) {
  const totals = [
    { label: 'Total Debit', value: summary?.postedTotalDebit },
    { label: 'Total Kredit', value: summary?.postedTotalCredit },
  ];

  return (
    <section aria-label="Ringkasan debit dan kredit jurnal Posted" className="mb-5 rounded-[10px] border border-[#e1e6f5] bg-[#f8f9fd] p-3 sm:p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-2 text-xs text-slate-600">
        <p>{formatJournalPeriod(dateFrom, dateTo)}</p>
        {summary && (
          <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
            <strong className="font-semibold text-[#172033]">{summary.total} jurnal</strong>
            <span className="inline-flex items-center gap-1.5"><span aria-hidden="true" className="size-1.5 rounded-full bg-amber-500" />{summary.draftCount} Draft</span>
            <span className="inline-flex items-center gap-1.5"><span aria-hidden="true" className="size-1.5 rounded-full bg-emerald-500" />{summary.postedCount} Posted</span>
          </div>
        )}
      </div>
      <dl className="grid gap-2 sm:grid-cols-2 sm:gap-3">
        {totals.map(({ label, value }) => (
          <div key={label} className="min-w-0 rounded-lg border border-[#dce2f4] bg-white px-3 py-2.5 sm:px-4 sm:py-3.5" title={`${label} jurnal Posted`}>
            <dt className="text-xs font-semibold text-slate-600">{label}</dt>
            <dd className="mt-1 break-words text-[21px] font-bold leading-tight tracking-tight text-[#172033] tabular-nums sm:text-2xl">
              {value == null ? '—' : `Rp ${journalNumber.format(value)}`}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
