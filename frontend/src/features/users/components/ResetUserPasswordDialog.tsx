import { useId, useState, type FormEvent } from 'react';
import { Modal } from '@/components/ui/Modal';
import { errorMessage } from '@/shared/api/http';
import { resetUserPassword } from '../api/user.api';
import type { User } from '../types/user.types';

export function ResetUserPasswordDialog({ user, onClose, onComplete }: { user: User; onClose: () => void; onComplete: () => void }) {
  const [adminPassword, setAdminPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    if (newPassword !== confirmPassword) { setError('Konfirmasi password tidak sama.'); return; }
    setError('');
    setBusy(true);
    try {
      await resetUserPassword(user.id, { adminPassword, newPassword, confirmPassword });
      onComplete();
    } catch (error) {
      setError(errorMessage(error));
      setAdminPassword('');
    } finally { setBusy(false); }
  }

  return <Modal open title="Reset password" description={user.name + ' · ' + user.email} dismissible={!busy} maxWidthClass="sm:max-w-lg" onClose={onClose}>
    <form onSubmit={submit} className="space-y-4 text-sm" autoComplete="off">
      <p className="rounded-lg bg-amber-50 p-3 text-amber-900">Semua sesi pengguna ini akan berakhir. Gunakan password baru sepanjang 15–128 karakter.</p>
      {error && <p role="alert" className="rounded-lg bg-rose-50 p-3 text-rose-700">{error}</p>}
      <PasswordField label="Password admin" value={adminPassword} onChange={setAdminPassword} current />
      <PasswordField label="Password baru" value={newPassword} onChange={setNewPassword} />
      <PasswordField label="Konfirmasi password baru" value={confirmPassword} onChange={setConfirmPassword} />
      <div className="flex justify-end gap-3">
        <button type="button" disabled={busy} onClick={onClose} className="rounded-lg border border-slate-300 px-4 py-2">Batal</button>
        <button type="submit" disabled={busy} className="rounded-lg bg-indigo-600 px-4 py-2 font-semibold text-white disabled:opacity-50">{busy ? 'Memproses…' : 'Reset password'}</button>
      </div>
    </form>
  </Modal>;
}

function PasswordField({ label, value, onChange, current = false }: {
  label: string; value: string; onChange: (value: string) => void; current?: boolean;
}) {
  const id = useId();
  const [visible, setVisible] = useState(false);
  return <div>
    <label htmlFor={id} className="font-medium">{label}</label>
    <div className="mt-1 flex overflow-hidden rounded-lg border border-slate-300 focus-within:ring-2 focus-within:ring-indigo-200">
      <input id={id} autoComplete={current ? 'off' : 'new-password'} className="min-w-0 flex-1 px-3 py-2 outline-none"
        type={visible ? 'text' : 'password'} required minLength={current ? 1 : 15} maxLength={128} value={value} onChange={(event) => onChange(event.target.value)} />
      <button type="button" aria-pressed={visible} aria-label={'Tampilkan ' + label.toLowerCase()} onClick={() => setVisible(!visible)}
        className="px-3 text-indigo-700">{visible ? 'Sembunyikan' : 'Tampilkan'}</button>
    </div>
  </div>;
}
