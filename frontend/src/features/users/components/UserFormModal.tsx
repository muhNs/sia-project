import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { Modal } from '@/components/ui/Modal';
import { useBranchScope } from '@/features/branches/hooks/useBranchScope';
import { USE_MOCK_API } from '@/shared/config';
import type { CreateUserPayload, UpdateUserPayload, User } from '../types/user.types';

interface Props {
  user?: User | null;
  isSubmitting: boolean;
  error?: string | null;
  onClose: () => void;
  onCreate: (payload: CreateUserPayload) => Promise<void>;
  onUpdate: (id: number, payload: UpdateUserPayload) => Promise<void>;
}
const input = 'mt-1 block min-h-11 w-full rounded-lg border border-slate-300 px-3 focus:ring-2 focus:ring-indigo-200';

export function UserFormModal({ user, isSubmitting, error, onClose, onCreate, onUpdate }: Props) {
  const { branches, loading, error: branchError, reload } = useBranchScope();
  const [name, setName] = useState(user?.name ?? '');
  const [email, setEmail] = useState(user?.email ?? '');
  const [branchId, setBranchId] = useState(user?.branchId ?? null);
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [confirmMove, setConfirmMove] = useState(false);
  const [formError, setFormError] = useState('');
  const admin = user?.role === 'ADMIN';
  const activeBranches = branches.filter((branch) => branch.status);
  const canAssign = USE_MOCK_API || admin || !!branchId;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (isSubmitting || !canAssign) return;
    setFormError('');
    if (user && !admin && branchId !== (user.branchId ?? null) && !confirmMove) {
      setConfirmMove(true);
      return;
    }
    try {
      if (user) {
        await onUpdate(user.id, { name: name.trim(), email: email.trim(), role: user.role, status: user.status, branchId });
      } else {
        if (password !== confirmPassword) {
          setFormError('Konfirmasi password tidak sama.');
          return;
        }
        await onCreate({ name: name.trim(), email: email.trim(), password, role: 'ACCOUNTANT', branchId: branchId ?? 0 });
      }
    } catch {
      // API errors are rendered by the parent mutation hook.
    }
  }

  return <Modal open onClose={onClose} dismissible={!isSubmitting} title={user ? 'Edit Pengguna' : 'Tambah Pengguna'} maxWidthClass="sm:max-w-lg">
    <form onSubmit={submit} className="space-y-4 text-sm">
      {(error || formError) && <p role="alert" className="rounded-lg bg-rose-50 p-3 text-rose-700">{formError || error}</p>}
      {confirmMove ? <p role="status" className="rounded-lg bg-amber-50 p-3 text-amber-900">Pindahkan {user?.name} ke cabang yang dipilih? Semua sesi pengguna akan dicabut. Jurnal historis tetap berada di cabang asal.</p>
        : <>
          <label className="block font-medium">Nama lengkap<input className={input} required maxLength={100} value={name} onChange={(event) => setName(event.target.value)} /></label>
          <label className="block font-medium">Email<input className={input} type="email" required maxLength={150} readOnly={admin} value={email} onChange={(event) => setEmail(event.target.value)} /></label>
          <p className="text-slate-600">Peran <strong>{admin ? 'Admin utama' : 'Akuntan'}</strong></p>
          {!admin && !USE_MOCK_API && <label className="block font-medium">Cabang
            <select className={input} required disabled={loading} value={branchId ?? ''} onChange={(event) => setBranchId(Number(event.target.value) || null)}>
              <option value="">{loading ? 'Memuat cabang…' : 'Pilih cabang aktif'}</option>
              {branchId && !activeBranches.some((branch) => branch.id === branchId) && <option value={branchId}>{user?.branch?.name ?? branchId} (Cabang saat ini)</option>}
              {activeBranches.map((branch) => <option key={branch.id} value={branch.id}>{branch.code} · {branch.name}</option>)}
            </select>
          </label>}
          {branchError && !admin && <p role="alert" className="text-rose-700">{branchError} <button type="button" className="underline" onClick={reload}>Muat ulang cabang</button></p>}
          {!admin && !USE_MOCK_API && !loading && !branchError && activeBranches.length === 0 &&
            <p className="text-slate-600">Belum ada cabang aktif. <Link className="text-indigo-700 underline" to="/branches">Kelola cabang</Link></p>}
          {!user && <div className="grid gap-3 sm:grid-cols-2">
            <label>Password (min 8 karakter)<input className={input} required type="password" minLength={8} maxLength={128}
              autoComplete="new-password" value={password} onChange={(event) => setPassword(event.target.value)} /></label>
            <label>Konfirmasi password<input className={input} required type="password" minLength={8} maxLength={128}
              autoComplete="new-password" value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} /></label>
          </div>}
        </>}
      <div className="flex justify-end gap-3">
        <button type="button" disabled={isSubmitting} onClick={confirmMove ? () => setConfirmMove(false) : onClose} className="rounded-lg border border-slate-300 px-4 py-2">Batal</button>
        <button type="submit" disabled={isSubmitting || !canAssign || !name.trim()} className="rounded-lg bg-indigo-600 px-4 py-2 font-semibold text-white disabled:opacity-50">{isSubmitting ? 'Menyimpan…' : confirmMove ? 'Konfirmasi pindah' : 'Simpan pengguna'}</button>
      </div>
    </form>
  </Modal>;
}
