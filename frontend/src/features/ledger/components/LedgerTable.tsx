import { ExternalLink } from 'lucide-react';
import { balanceSideLabel, formatLedgerCurrency } from '../ledger.format';
import type { LedgerEntry } from '../types/ledger.types';

interface LedgerTableProps {
  entries: LedgerEntry[];
  isLoading?: boolean;
  onOpenJournal: (journalId: number) => void;
}

const formatDate = (date: string) =>
  new Intl.DateTimeFormat('id-ID', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  }).format(new Date(`${date}T00:00:00`));

export function LedgerTable({ entries, isLoading = false, onOpenJournal }: LedgerTableProps) {
  return (
    <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div
        role="region"
        aria-label="Tabel mutasi buku besar"
        tabIndex={0}
        className="overflow-x-auto focus:outline-none focus:ring-2 focus:ring-inset focus:ring-indigo-500"
      >
        <table className="min-w-full divide-y divide-slate-200 text-sm">
          <caption className="sr-only">
            Mutasi jurnal terposting beserta saldo berjalan untuk akun dan periode yang dipilih.
          </caption>
          <thead className="sticky top-0 z-10 bg-slate-50">
            <tr className="text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
              <th scope="col" className="px-5 py-3.5">Tanggal</th>
              <th scope="col" className="px-5 py-3.5">Kode Transaksi</th>
              <th scope="col" className="min-w-72 px-5 py-3.5">Deskripsi</th>
              <th scope="col" className="px-5 py-3.5 text-right">Debit</th>
              <th scope="col" className="px-5 py-3.5 text-right">Kredit</th>
              <th scope="col" className="px-5 py-3.5 text-right">Saldo</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {isLoading ? (
              <tr>
                <td colSpan={6} className="px-5 py-12 text-center text-slate-500" aria-live="polite">
                  Memuat data buku besar...
                </td>
              </tr>
            ) : entries.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-5 py-12 text-center text-slate-500">
                  Tidak ada transaksi pada akun dan periode yang dipilih.
                </td>
              </tr>
            ) : (
              entries.map((entry) => (
                <tr key={entry.id} className="transition hover:bg-slate-50/70">
                  <td className="whitespace-nowrap px-5 py-4 text-slate-600">{formatDate(entry.transactionDate)}</td>
                  <td className="whitespace-nowrap px-5 py-4">
                    <button
                      type="button"
                      onClick={() => onOpenJournal(entry.journalId)}
                      aria-label={`Buka detail jurnal ${entry.journalCode}`}
                      className="inline-flex items-center gap-1.5 font-semibold text-indigo-600 hover:text-indigo-800 hover:underline"
                    >
                      {entry.journalCode}
                      <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                    {entry.journalType === 'OPENING' && (
                      <span className="mt-1 block text-[11px] font-medium text-slate-400">Saldo awal</span>
                    )}
                  </td>
                  <td className="px-5 py-4 text-slate-700">{entry.description}</td>
                  <td className="whitespace-nowrap px-5 py-4 text-right font-medium text-slate-700 tabular-nums">
                    {formatLedgerCurrency(entry.debit, true)}
                  </td>
                  <td className="whitespace-nowrap px-5 py-4 text-right font-medium text-slate-700 tabular-nums">
                    {formatLedgerCurrency(entry.credit, true)}
                  </td>
                  <td className="whitespace-nowrap px-5 py-4 text-right font-semibold text-slate-900 tabular-nums">
                    {formatLedgerCurrency(entry.runningBalance)}
                    <span className="mt-0.5 block text-[11px] font-medium text-slate-400">
                      {balanceSideLabel(entry.runningBalanceSide)}
                    </span>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
