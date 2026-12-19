import { useBranchScope } from '@/features/branches/hooks/useBranchScope';
import { Search } from 'lucide-react';
import type { UserFilters as UserFilterType } from '../types/user.types';

interface Props {
  filters: UserFilterType;
  onChange: (next: UserFilterType) => void;
}

export function UserFilters({ filters, onChange }: Props) {
  const { branches, loading } = useBranchScope();
  return (
    <div className="grid gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:grid-cols-2 xl:grid-cols-[minmax(0,1fr)_160px_160px_180px]">
      <label className="block text-sm font-medium text-slate-700">
        Cari pengguna
        <span className="relative mt-1.5 block">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            name="user-search"
            type="search"
            maxLength={150}
            value={filters.search}
            onChange={(event) => onChange({ ...filters, search: event.target.value, page: 1 })}
            placeholder="Nama atau email pengguna"
            className="h-11 w-full rounded-lg border border-slate-300 bg-white pl-9 pr-3 text-base text-slate-900 outline-none transition placeholder:text-slate-400 focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
          />
        </span>
      </label>

      <label className="block text-sm font-medium text-slate-700">Peran
        <select
          name="user-role"
          value={filters.role}
          onChange={(event) => onChange({ ...filters, role: event.target.value as UserFilterType['role'], page: 1 })}
          className="mt-1.5 h-11 w-full rounded-lg border border-slate-300 bg-white px-3 text-base text-slate-700 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
        >
          <option value="ALL">Semua peran</option>
          <option value="ADMIN">Admin</option>
          <option value="ACCOUNTANT">Akuntan</option>
        </select>
      </label>

      <label className="block text-sm font-medium text-slate-700">Status
        <select
          name="user-status"
          value={filters.status}
          onChange={(event) => onChange({ ...filters, status: event.target.value as UserFilterType['status'], page: 1 })}
          className="mt-1.5 h-11 w-full rounded-lg border border-slate-300 bg-white px-3 text-base text-slate-700 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
        >
          <option value="ALL">Semua status</option>
          <option value="ACTIVE">Aktif</option>
          <option value="INACTIVE">Tidak aktif</option>
        </select>
      </label>
      <label className="block text-sm font-medium text-slate-700">Cabang
        <select disabled={loading} value={filters.branchId ?? ''} onChange={(event) => onChange({ ...filters, branchId: Number(event.target.value) || undefined, page: 1 })}
          className="mt-1.5 h-11 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm">
          <option value="">Semua cabang</option>
          {branches.map((branch) => <option key={branch.id} value={branch.id}>{branch.code} · {branch.name}</option>)}
        </select>
      </label>
    </div>
  );
}
