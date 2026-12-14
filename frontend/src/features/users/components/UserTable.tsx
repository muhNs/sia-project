import { MoreHorizontal, Pencil, Power, PowerOff } from 'lucide-react';
import { useState } from 'react';
import type { User } from '../types/user.types';
import { UserRoleBadge } from './UserRoleBadge';
import { UserStatusBadge } from './UserStatusBadge';

interface Props {
  users: User[];
  isLoading: boolean;
  onEdit: (user: User) => void;
  onToggleStatus: (user: User) => void;
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat('id-ID', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  }).format(new Date(value));
}

export function UserTable({ users, isLoading, onEdit, onToggleStatus }: Props) {
  const [openMenu, setOpenMenu] = useState<number | null>(null);

  if (isLoading) {
    return (
      <div className="grid min-h-72 place-items-center rounded-xl border border-slate-200 bg-white text-sm text-slate-500 shadow-sm">
        Memuat data pengguna...
      </div>
    );
  }

  if (!users.length) {
    return (
      <div className="grid min-h-72 place-items-center rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center shadow-sm">
        <div>
          <p className="font-semibold text-slate-800">Pengguna tidak ditemukan</p>
          <p className="mt-1 text-sm text-slate-500">Ubah kata pencarian atau filter yang digunakan.</p>
        </div>
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-slate-200">
          <thead className="bg-slate-50">
            <tr className="text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
              <th className="px-5 py-3">Pengguna</th>
              <th className="px-5 py-3">Role</th>
              <th className="px-5 py-3">Status</th>
              <th className="px-5 py-3">Dibuat</th>
              <th className="px-5 py-3 text-right">Aksi</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {users.map((user) => (
              <tr key={user.id} className="text-sm text-slate-700 transition hover:bg-slate-50/70">
                <td className="px-5 py-4">
                  <div className="flex items-center gap-3">
                    <div className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-indigo-100 font-semibold text-indigo-700">
                      {user.name
                        .split(' ')
                        .slice(0, 2)
                        .map((word) => word.charAt(0).toUpperCase())
                        .join('')}
                    </div>
                    <div>
                      <p className="font-semibold text-slate-900">{user.name}</p>
                      <p className="mt-0.5 text-xs text-slate-500">{user.email}</p>
                    </div>
                  </div>
                </td>
                <td className="px-5 py-4"><UserRoleBadge role={user.role} /></td>
                <td className="px-5 py-4"><UserStatusBadge status={user.status} /></td>
                <td className="whitespace-nowrap px-5 py-4 text-slate-500">{formatDate(user.createdAt)}</td>
                <td className="relative px-5 py-4 text-right">
                  <button
                    type="button"
                    onClick={() => setOpenMenu(openMenu === user.id ? null : user.id)}
                    className="inline-grid h-9 w-9 place-items-center rounded-lg text-slate-500 transition hover:bg-slate-100 hover:text-slate-800"
                    aria-label={`Aksi untuk ${user.name}`}
                  >
                    <MoreHorizontal className="h-5 w-5" />
                  </button>

                  {openMenu === user.id && (
                    <div className="absolute right-5 top-12 z-20 w-44 overflow-hidden rounded-lg border border-slate-200 bg-white py-1 text-left shadow-lg">
                      <button
                        type="button"
                        onClick={() => {
                          setOpenMenu(null);
                          onEdit(user);
                        }}
                        className="flex w-full items-center gap-2 px-3 py-2 text-sm text-slate-700 hover:bg-slate-50"
                      >
                        <Pencil className="h-4 w-4" /> Edit Pengguna
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setOpenMenu(null);
                          onToggleStatus(user);
                        }}
                        className={`flex w-full items-center gap-2 px-3 py-2 text-sm hover:bg-slate-50 ${
                          user.status === 'ACTIVE' ? 'text-rose-600' : 'text-emerald-700'
                        }`}
                      >
                        {user.status === 'ACTIVE' ? (
                          <PowerOff className="h-4 w-4" />
                        ) : (
                          <Power className="h-4 w-4" />
                        )}
                        {user.status === 'ACTIVE' ? 'Nonaktifkan' : 'Aktifkan'}
                      </button>
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
