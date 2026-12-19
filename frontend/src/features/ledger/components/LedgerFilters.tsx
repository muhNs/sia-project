import { CalendarDays, Search } from 'lucide-react';
import type { LedgerAccountOption, LedgerFilters as LedgerFilterValue } from '../types/ledger.types';

interface LedgerFiltersProps {
  accounts: LedgerAccountOption[];
  value: LedgerFilterValue;
  onChange: (next: LedgerFilterValue) => void;
  accountLoading?: boolean;
}

export function LedgerFilters({ accounts, value, onChange, accountLoading = false }: LedgerFiltersProps) {
  function update<K extends keyof LedgerFilterValue>(key: K, nextValue: LedgerFilterValue[K]) {
    onChange({ ...value, [key]: nextValue, page: key === 'page' ? Number(nextValue) : 1 });
  }

  return (
    <section aria-label="Filter buku besar" className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="grid gap-4 lg:grid-cols-[1.6fr_1fr_1fr]">
        <label className="space-y-1.5">
          <span className="text-sm font-medium text-slate-700">Akun CoA</span>
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <select
              name="accountCode"
              value={value.accountCode}
              disabled={accountLoading}
              onChange={(event) => update('accountCode', event.target.value)}
              className="h-11 w-full appearance-none rounded-xl border border-slate-200 bg-white pl-10 pr-4 text-sm text-slate-700 outline-none transition focus:border-indigo-500 focus:ring-4 focus:ring-indigo-100 disabled:bg-slate-50"
            >
              <option value="">{accountLoading ? 'Memuat akun...' : 'Pilih akun...'}</option>
              {accounts.map((account) => (
                <option key={account.id ?? account.code} value={account.code}>
                  {account.code} - {account.name}{account.status === 'INACTIVE' ? ' (Nonaktif)' : ''}
                </option>
              ))}
            </select>
          </div>
        </label>

        <label className="space-y-1.5">
          <span className="text-sm font-medium text-slate-700">Dari tanggal</span>
          <div className="relative">
            <CalendarDays className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              name="dateFrom"
              type="date"
              value={value.dateFrom}
              onChange={(event) => update('dateFrom', event.target.value)}
              className="h-11 w-full rounded-xl border border-slate-200 bg-white pl-10 pr-3 text-sm text-slate-700 outline-none transition focus:border-indigo-500 focus:ring-4 focus:ring-indigo-100"
            />
          </div>
        </label>

        <label className="space-y-1.5">
          <span className="text-sm font-medium text-slate-700">Sampai tanggal</span>
          <div className="relative">
            <CalendarDays className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              name="dateTo"
              type="date"
              min={value.dateFrom || undefined}
              value={value.dateTo}
              onChange={(event) => update('dateTo', event.target.value)}
              className="h-11 w-full rounded-xl border border-slate-200 bg-white pl-10 pr-3 text-sm text-slate-700 outline-none transition focus:border-indigo-500 focus:ring-4 focus:ring-indigo-100"
            />
          </div>
        </label>
      </div>
    </section>
  );
}
