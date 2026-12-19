import { useAuth } from '@/features/auth/authContext';
import { useBranchScope } from '../hooks/useBranchScope';

export function BranchSelector({ required = false }: { required?: boolean }) {
  const { user } = useAuth();
  const { branchId, branches, selectBranch, loading, error, reload } = useBranchScope();
  if (user?.role !== 'ADMIN') {
    return user?.branch && <span title={user.branch.name} className="block truncate text-xs font-medium text-slate-600">
      {user.branch.code} · {user.branch.name}
    </span>;
  }
  return <div className="flex items-center gap-2">
    <select aria-label="Cabang aktif" value={branchId ?? ''} disabled={loading || !!error}
      onChange={(event) => selectBranch(event.target.value ? Number(event.target.value) : undefined)}
      className="max-w-full rounded-lg border border-slate-200 bg-white px-2 py-1 text-sm text-slate-700 focus:ring-2 focus:ring-indigo-500">
      <option value="">{loading ? 'Memuat cabang…' : required ? 'Pilih cabang' : 'Semua Cabang'}</option>
      {branchId && !branches.some((branch) => branch.id === branchId) &&
        <option value={branchId}>Cabang #{branchId}</option>}
      {branches.map((branch) => <option key={branch.id} value={branch.id}>
        {branch.code} · {branch.name}{branch.status ? '' : ' (Nonaktif)'}
      </option>)}
    </select>
    {error && <button type="button" title={error} onClick={reload} className="text-xs text-indigo-700 underline">Muat ulang cabang</button>}
  </div>;
}
