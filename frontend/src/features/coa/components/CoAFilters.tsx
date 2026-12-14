import { Search, SlidersHorizontal } from 'lucide-react';
import type { AccountListQuery } from '../types/coa.types';

interface CoAFiltersProps {
  value: AccountListQuery;
  onChange: (value: AccountListQuery) => void;
}

export function CoAFilters({ value, onChange }: CoAFiltersProps) {
  function patch(next: Partial<AccountListQuery>) {
    onChange({ ...value, ...next, page: 1 });
  }

  return (
    <div className="mb-5 flex items-end gap-[22px] max-[1200px]:flex-wrap">
      <label className="flex h-8 min-w-[180px] flex-1 items-center gap-2 rounded-md border border-[#cfd5ee] px-2.5 [&_input]:border-0 [&_input]:bg-transparent [&_input]:p-0 [&_input]:shadow-none" aria-label="Cari kode atau nama akun">
        <Search size={17} />
        <input className="h-8 w-full min-w-0 rounded-[5px] border border-[#cfd5ee] bg-white px-2.5 py-1.5 text-[11px] font-normal text-[#151b3d] outline-none focus:border-[#5065ff] focus:shadow-[0_0_0_2px_#5065ff15]"
          value={value.search}
          onChange={(event) => patch({ search: event.target.value })}
          placeholder="Cari kode atau nama akun..."
        />
      </label>

      <div className="grid flex-[1.3] grid-cols-2 gap-[30px] max-[700px]:basis-full max-[700px]:gap-3">
        <label className="flex min-w-0 flex-col gap-[5px] text-[11px] font-semibold">
          <span>Kelompok Akun</span>
          <select className="h-8 w-full min-w-0 rounded-[5px] border border-[#cfd5ee] bg-white px-2.5 py-1.5 text-[11px] font-normal text-[#151b3d] outline-none focus:border-[#5065ff] focus:shadow-[0_0_0_2px_#5065ff15]" value={value.group} onChange={(event) => patch({ group: event.target.value as AccountListQuery['group'] })}>
            <option value="">Semua</option>
            <option value="ASSET">Aset</option>
            <option value="LIABILITY">Liabilitas</option>
            <option value="EQUITY">Ekuitas</option>
            <option value="REVENUE">Pendapatan</option>
            <option value="EXPENSE">Beban</option>
          </select>
        </label>

        <label className="flex min-w-0 flex-col gap-[5px] text-[11px] font-semibold">
          <span>Status</span>
          <select className="h-8 w-full min-w-0 rounded-[5px] border border-[#cfd5ee] bg-white px-2.5 py-1.5 text-[11px] font-normal text-[#151b3d] outline-none focus:border-[#5065ff] focus:shadow-[0_0_0_2px_#5065ff15]" value={value.status} onChange={(event) => patch({ status: event.target.value as AccountListQuery['status'] })}>
            <option value="">Semua</option>
            <option value="ACTIVE">Aktif</option>
            <option value="INACTIVE">Tidak Aktif</option>
          </select>
        </label>
      </div>

      <div className="hidden">
        <SlidersHorizontal size={15} /> Filter CoA
      </div>
    </div>
  );
}
