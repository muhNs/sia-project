import type { User } from '../types/user.types';
import { UserRoleBadge } from './UserRoleBadge';
import { UserStatusBadge } from './UserStatusBadge';
import { USE_MOCK_API } from '@/shared/config';

interface Props {
  users: User[];
  isLoading: boolean;
  onEdit: (user: User) => void;
  onToggleStatus: (user: User) => void;
  onResetPassword: (user: User) => void;
}

export function UserTable({ users, isLoading, onEdit, onToggleStatus, onResetPassword }: Props) {
  if (isLoading || !users.length) return <div role="status" className="rounded-xl border border-slate-200 bg-white px-5 py-10 text-center text-sm text-slate-600">
    {isLoading ? 'Memuat data pengguna…' : 'Tidak ada pengguna yang sesuai dengan filter.'}
  </div>;

  return <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
    <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
      <caption className="sr-only">Daftar pengguna</caption>
      <thead className="bg-slate-50 text-xs uppercase text-slate-600"><tr>
        {['Pengguna', 'Peran', 'Cabang', 'Status', 'Aksi'].map((label) => <th key={label} scope="col" className="px-5 py-3">{label}</th>)}
      </tr></thead>
      <tbody className="divide-y divide-slate-100">
        {users.map((user) => <tr key={user.id} className="text-slate-700 hover:bg-slate-50">
          <td className="px-5 py-3"><span className="font-semibold text-slate-900">{user.name}</span><p className="text-xs text-slate-600">{user.email}</p></td>
          <td className="px-5 py-3"><UserRoleBadge role={user.role} />{user.role === 'ADMIN' && <p className="mt-1 text-xs text-slate-500">Pengguna utama</p>}</td>
          <td className="px-5 py-3">{user.branch ? user.branch.code + ' · ' + user.branch.name : '—'}</td>
          <td className="px-5 py-3"><UserStatusBadge status={user.status} /></td>
          <td className="px-5 py-3"><div className="flex flex-wrap gap-x-3 gap-y-1 whitespace-nowrap">
            <button type="button" className="text-indigo-700 hover:underline" aria-label={'Edit ' + user.name} onClick={() => onEdit(user)}>Edit</button>
            {user.role !== 'ADMIN' && <>
              <button type="button" className="text-indigo-700 hover:underline" onClick={() => onToggleStatus(user)}>{user.status === 'ACTIVE' ? 'Nonaktifkan' : 'Aktifkan'}</button>
              {!USE_MOCK_API && <button type="button" className="text-indigo-700 hover:underline" onClick={() => onResetPassword(user)}>Reset password</button>}
            </>}
          </div></td>
        </tr>)}
      </tbody>
    </table>
  </div>;
}
