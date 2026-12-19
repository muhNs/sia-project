import { PageShell } from '@/components/layout/PageShell';
import { Plus } from 'lucide-react';
import { useState } from 'react';
import { ConfirmUserStatusDialog } from '../components/ConfirmUserStatusDialog';
import { UserFilters } from '../components/UserFilters';
import { UserFormModal } from '../components/UserFormModal';
import { UserPagination } from '../components/UserPagination';
import { ResetUserPasswordDialog } from '../components/ResetUserPasswordDialog';
import { UserTable } from '../components/UserTable';
import { useUserMutation } from '../hooks/useUserMutation';
import { useUsers } from '../hooks/useUsers';
import type {
  CreateUserPayload,
  UpdateUserPayload,
  User,
  UserFilters as UserFilterType,
} from '../types/user.types';

export function UserManagementPage() {
  const [filters, setFilters] = useState<UserFilterType>({
    search: '',
    role: 'ALL',
    status: 'ALL',
    page: 1,
    pageSize: 10,
  });
  const [formOpen, setFormOpen] = useState(false);
  const [editingUser, setEditingUser] = useState<User | null>(null);
  const [statusUser, setStatusUser] = useState<User | null>(null);
  const [resetUser, setResetUser] = useState<User | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const { data, isLoading, error, refetch } = useUsers(filters);
  const mutation = useUserMutation();

  function openCreate() {
    mutation.clearError();
    setEditingUser(null);
    setFormOpen(true);
  }

  function openEdit(user: User) {
    mutation.clearError();
    setEditingUser(user);
    setFormOpen(true);
  }

  async function handleCreate(payload: CreateUserPayload) {
    await mutation.create(payload);
    setFormOpen(false);
    setNotice('Pengguna berhasil ditambahkan.');
    refetch();
  }

  async function handleUpdate(id: number, payload: UpdateUserPayload) {
    await mutation.update(id, payload);
    setFormOpen(false);
    setEditingUser(null);
    setNotice('Data pengguna berhasil diperbarui.');
    refetch();
  }

  async function handleToggleStatus() {
    if (!statusUser) return;
    const nextStatus = statusUser.status === 'ACTIVE' ? 'INACTIVE' : 'ACTIVE';
    try { await mutation.updateStatus(statusUser.id, { status: nextStatus }); }
    catch { return; }
    setNotice(
      nextStatus === 'ACTIVE'
        ? 'Pengguna berhasil diaktifkan.'
        : 'Pengguna berhasil dinonaktifkan.',
    );
    setStatusUser(null);
    refetch();
  }

  return (
    <PageShell
      title="Manajemen Pengguna"
      subtitle="Kelola akun Admin dan Akuntan yang dapat mengakses sistem."
      action={
        <button
          type="button"
          onClick={openCreate}
          className="inline-flex h-10 items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700"
        >
          <Plus className="h-4 w-4" /> Tambah Pengguna
        </button>
      }
    >
      {notice && (
        <div className="flex items-center justify-between rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
          <span>{notice}</span>
          <button type="button" onClick={() => setNotice(null)} className="font-semibold">Tutup</button>
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error} <button type="button" className="underline" onClick={refetch}>Coba lagi</button>
        </div>
      )}

      <UserFilters filters={filters} onChange={setFilters} />

      <UserTable
        users={data.items}
        isLoading={isLoading}
        onEdit={openEdit}
        onToggleStatus={(user) => { mutation.clearError(); setStatusUser(user); }}
        onResetPassword={setResetUser}
      />

      <div className="flex flex-col gap-3 text-sm text-slate-500 sm:flex-row sm:items-center sm:justify-between">
        <span>
          Menampilkan {data.items.length ? (data.page - 1) * data.pageSize + 1 : 0}–
          {Math.min(data.page * data.pageSize, data.total)} dari {data.total} pengguna
        </span>
        <UserPagination
          page={data.page}
          totalPages={data.totalPages}
          onPageChange={(page) => setFilters((current) => ({ ...current, page }))}
        />
      </div>

      {formOpen && <UserFormModal
        key={editingUser?.id ?? 'create'}
        user={editingUser}
        isSubmitting={mutation.isSubmitting}
        error={mutation.error}
        onClose={() => {
          setFormOpen(false);
          setEditingUser(null);
          mutation.clearError();
        }}
        onCreate={handleCreate}
        onUpdate={handleUpdate}
      />}

      {resetUser && <ResetUserPasswordDialog user={resetUser} onClose={() => setResetUser(null)} onComplete={() => {
        setResetUser(null);
        setNotice('Password diperbarui dan sesi pengguna telah dicabut.');
      }} />}

      <ConfirmUserStatusDialog
        user={statusUser}
        error={mutation.error}
        isSubmitting={mutation.isSubmitting}
        onClose={() => setStatusUser(null)}
        onConfirm={handleToggleStatus}
      />
    </PageShell>
  );
}
