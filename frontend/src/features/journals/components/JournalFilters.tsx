import { RotateCcw, Search } from 'lucide-react';
import { defaultJournalPeriod } from '../journal.helpers';
import type { AccountOption, JournalListQuery } from '../types/journal.types';

interface JournalFiltersProps {
  value: JournalListQuery;
  accounts: AccountOption[];
  accountFilterEnabled: boolean;
  onChange: (query: JournalListQuery) => void;
}

const fieldStyle = 'h-9 w-full min-w-0 rounded-md border border-[#cfd5ee] bg-white px-2.5 text-xs font-normal text-[#172033] outline-none focus:border-[#5065ff] focus:ring-2 focus:ring-[#5065ff15]';
const labelStyle = 'flex min-w-0 flex-col gap-1.5 text-[11px] font-semibold text-[#303963]';

export function JournalFilters({ value, accounts, accountFilterEnabled, onChange }: JournalFiltersProps) {
  function patch(next: Partial<JournalListQuery>) {
    onChange({ ...value, ...next, page: 1 });
  }
  function reset() {
    patch({ ...defaultJournalPeriod(), search: '', status: '', source: '', accountCode: '' });
  }
  return (
    <div className="mb-5 space-y-3">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-[minmax(220px,1fr)_160px_160px]">
        <label className={labelStyle + ' col-span-2 lg:col-span-1'}>
          <span>Cari jurnal</span>
          <div className="relative"><Search size={15} className="pointer-events-none absolute top-3 left-3 text-[#78829c]" /><input className={fieldStyle + ' pl-9'} maxLength={100} value={value.search} onChange={event => patch({ search: event.target.value })} placeholder="Kode transaksi, deskripsi, atau akun..." /></div>
        </label>
        <label className={labelStyle}><span>Tanggal mulai</span><input type="date" className={fieldStyle} value={value.dateFrom} onChange={event => patch({ dateFrom: event.target.value })} /></label>
        <label className={labelStyle}><span>Tanggal akhir</span><input type="date" className={fieldStyle} value={value.dateTo} onChange={event => patch({ dateTo: event.target.value })} /></label>
      </div>
      <div className="grid grid-cols-2 items-end gap-3 lg:grid-cols-[140px_minmax(180px,1fr)_140px_auto]">
        <label className={labelStyle}><span>Status</span><select className={fieldStyle} value={value.status} onChange={event => patch({ status: event.target.value as JournalListQuery['status'] })}><option value="">Semua status</option><option value="DRAFT">DRAFT</option><option value="POSTED">POSTED</option></select></label>
        <label className={labelStyle}><span>Akun</span><select className={fieldStyle} disabled={!accountFilterEnabled} value={value.accountCode} onChange={event => patch({ accountCode: event.target.value })}><option value="">{accountFilterEnabled ? 'Semua akun' : 'Pilih satu cabang'}</option>{accounts.map(account => <option key={account.id ?? account.code} value={account.code}>{account.code} · {account.name}</option>)}</select></label>
        <label className={labelStyle}><span>Sumber</span><select className={fieldStyle} value={value.source} onChange={event => patch({ source: event.target.value as JournalListQuery['source'] })}><option value="">Semua sumber</option><option value="MANUAL">Manual</option><option value="AI_AGENT">Asisten AI</option></select></label>
        <button type="button" onClick={reset} className="inline-flex h-9 items-center justify-center gap-1.5 rounded-md border border-[#dce2f4] bg-[#f8f9fd] px-3 text-xs font-medium text-[#64708b] hover:bg-[#eef0fa]"><RotateCcw size={13} /> Reset filter</button>
      </div>
    </div>
  );
}
