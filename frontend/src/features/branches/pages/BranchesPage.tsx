import { useCallback, useState, type FormEvent } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Plus } from 'lucide-react';
import { PageShell } from '@/components/layout/PageShell';
import { Modal } from '@/components/ui/Modal';
import { useAuth } from '@/features/auth/authContext';
import { UserPagination } from '@/features/users/components/UserPagination';
import { UserStatusBadge } from '@/features/users/components/UserStatusBadge';
import { errorMessage } from '@/shared/api/http';
import { useApiRead } from '@/shared/api/useApiRead';
import { getBranch, getBranches, saveBranch, setBranchStatus } from '../api/branch.api';
import { BranchConfigPanel } from '../components/BranchConfigPanel';
import { useBranchScope } from '../hooks/useBranchScope';
import type { Branch, BranchStatus } from '../types/branch.types';

const field = 'min-h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm focus:ring-2 focus:ring-indigo-200';
const action = 'rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50';
type Dialog = { kind: 'edit'; branch?: Branch } | { kind: 'status'; branch: Branch } | { kind: 'detail'; id: number; name?: string };

export function BranchesPage() {
  const { user } = useAuth();
  if (user?.role === 'ADMIN') return <BranchManagement />;
  return <PageShell title="Cabang Saya">{user?.branchId
    ? <BranchDetails id={user.branchId} editable />
    : <p role="alert" className="text-sm text-slate-600">Akun Anda belum memiliki cabang. Hubungi administrator.</p>}
  </PageShell>;
}

function BranchManagement() {
  const [query, setQuery] = useState({ search: '', status: 'ALL' as BranchStatus, page: 1, pageSize: 10 });
  const [params, setParams] = useSearchParams();
  const [dialog, setDialog] = useState<Dialog | undefined>(() => {
    if (params.get('new') === '1') return { kind: 'edit' };
    const id = Number(params.get('branchId'));
    return Number.isSafeInteger(id) && id > 0 ? { kind: 'detail', id } : undefined;
  });
  function closeDialog() {
    setDialog(undefined);
    if (params.has('new') || params.has('branchId')) {
      const next = new URLSearchParams(params);
      next.delete('new');
      next.delete('branchId');
      setParams(next, { replace: true });
    }
  }
  const [notice, setNotice] = useState('');
  const scope = useBranchScope();
  const load = useCallback((signal: AbortSignal) => getBranches(query, signal), [query]);
  const { data, loading, error, reload } = useApiRead(load);

  function complete(message: string) {
    closeDialog();
    setNotice(message);
    reload();
    scope.reload();
  }

  return <PageShell title="Manajemen Cabang" action={<button type="button" className={action}
    onClick={() => setDialog({ kind: 'edit' })}><Plus aria-hidden="true" className="mr-1 inline size-4" /> Tambah Cabang</button>}>
    {notice && <p role="status" className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">{notice}</p>}
    <div className="flex flex-wrap gap-3">
      <input className={field} aria-label="Cari cabang" placeholder="Cari nama atau kode" type="search" maxLength={100}
        value={query.search} onChange={(event) => setQuery({ ...query, page: 1, search: event.target.value })} />
      <select className={field} aria-label="Status cabang" value={query.status}
        onChange={(event) => setQuery({ ...query, page: 1, status: event.target.value as BranchStatus })}>
        <option value="ALL">Semua status</option><option value="ACTIVE">Aktif</option><option value="INACTIVE">Nonaktif</option>
      </select>
      <select className={field} aria-label="Cabang per halaman" value={query.pageSize}
        onChange={(event) => setQuery({ ...query, page: 1, pageSize: Number(event.target.value) })}>
        {[10, 25, 50, 100].map((size) => <option key={size} value={size}>{size} per halaman</option>)}
      </select>
    </div>
    {loading && <p role="status" className="text-sm text-slate-600">Memuat cabang…</p>}
    {error && <p role="alert" className="text-sm text-rose-700">{error} <button className="underline" onClick={reload}>Coba lagi</button></p>}
    {data && <div className="space-y-3">
      {data.items.length === 0 ? <p className="rounded-xl border border-dashed border-slate-300 bg-white p-6 text-sm text-slate-600">
        {query.search || query.status !== 'ALL' ? 'Tidak ada cabang yang sesuai dengan filter.' : 'Belum ada cabang. Tambahkan cabang untuk menugaskan akuntan.'}
      </p> : <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
        <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
          <caption className="sr-only">Daftar cabang</caption>
          <thead className="bg-slate-50 text-xs font-semibold uppercase text-slate-600">
            <tr>{['Kode', 'Nama Cabang', 'Alamat', 'Status', 'Aksi'].map((label) => <th scope="col" key={label} className="px-4 py-3">{label}</th>)}</tr>
          </thead>
          <tbody className="divide-y divide-slate-100">{data.items.map((branch) => <tr key={branch.id}>
            <td className="whitespace-nowrap px-4 py-3 font-semibold">{branch.code}</td><td className="px-4 py-3">{branch.name}</td>
            <td className="px-4 py-3 text-slate-600">{branch.address || '—'}</td>
            <td className="px-4 py-3"><UserStatusBadge status={branch.status ? 'ACTIVE' : 'INACTIVE'} /></td>
            <td className="px-4 py-3"><div className="flex gap-3 whitespace-nowrap text-indigo-700">
              <button className="hover:underline" aria-label={'Lihat ' + branch.name} onClick={() => setDialog({ kind: 'detail', id: branch.id, name: branch.name })}>Lihat</button>
              <button className="hover:underline" aria-label={'Edit ' + branch.name} onClick={() => setDialog({ kind: 'edit', branch })}>Edit</button>
              <button className={branch.status ? 'text-rose-700 hover:underline' : 'hover:underline'}
                onClick={() => setDialog({ kind: 'status', branch })}>{branch.status ? 'Nonaktifkan' : 'Aktifkan'}</button>
            </div></td>
          </tr>)}</tbody>
        </table>
      </div>}
      <div className="flex flex-wrap items-center justify-between gap-3 text-sm text-slate-600">
        <span>{data.total} cabang</span>
        <UserPagination page={data.page} totalPages={data.totalPages} onPageChange={(page) => setQuery({ ...query, page })} />
      </div>
    </div>}
    {dialog?.kind === 'detail' && <Modal open title={dialog.name ?? 'Detail Cabang'} onClose={closeDialog}>
      <BranchDetails id={dialog.id} />
    </Modal>}
    {(dialog?.kind === 'edit' || dialog?.kind === 'status') &&
      <BranchMutationDialog dialog={dialog} onClose={closeDialog} onComplete={complete} />}
  </PageShell>;
}

function BranchDetails({ id, editable = false }: { id: number; editable?: boolean }) {
  const load = useCallback((signal: AbortSignal) => getBranch(id, signal), [id]);
  const { data, loading, error, reload } = useApiRead(load);
  if (loading) return <p role="status" className="text-sm">Memuat detail cabang…</p>;
  if (!data) return <p role="alert" className="text-sm text-rose-700">{error} <button className="underline" onClick={reload}>Coba lagi</button></p>;
  return <div className="space-y-4 text-sm">
    <dl className="grid gap-4 rounded-xl border border-slate-200 bg-white p-4 sm:grid-cols-2">
      <div><dt className="text-slate-500">Cabang</dt><dd className="font-semibold">{data.code} · {data.name}</dd></div>
      <div><dt className="text-slate-500">Status</dt><dd><UserStatusBadge status={data.status ? 'ACTIVE' : 'INACTIVE'} /></dd></div>
      <div className="sm:col-span-2"><dt className="text-slate-500">Alamat</dt><dd>{data.address || '—'}</dd></div>
    </dl>
    <BranchConfigPanel branchId={id} editable={editable} />
  </div>;
}

function BranchMutationDialog({ dialog, onClose, onComplete }: {
  dialog: Extract<Dialog, { kind: 'edit' }> | { kind: 'status'; branch: Branch };
  onClose: () => void;
  onComplete: (message: string) => void;
}) {
  const branch = dialog.branch;
  const [code, setCode] = useState(branch?.code ?? '');
  const [name, setName] = useState(branch?.name ?? '');
  const [address, setAddress] = useState(branch?.address ?? '');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const statusMode = dialog.kind === 'status';
  const deactivate = statusMode && dialog.branch.status;
  const title = statusMode ? deactivate ? 'Nonaktifkan cabang' : 'Aktifkan cabang' : branch ? 'Edit Cabang' : 'Tambah Cabang';

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setError('');
    setBusy(true);
    try {
      if (dialog.kind === 'status') await setBranchStatus(dialog.branch.id, !dialog.branch.status);
      else await saveBranch({ code: code.trim().toUpperCase(), name: name.trim(), address: address.trim() || null }, branch?.id);
      onComplete(statusMode ? 'Status cabang diperbarui.' : 'Cabang berhasil disimpan.');
    } catch (error) { setError(errorMessage(error)); }
    finally { setBusy(false); }
  }

  return <Modal open title={title} maxWidthClass="sm:max-w-lg" dismissible={!busy} onClose={onClose}>
    <form className="space-y-4 text-sm" onSubmit={submit}>
      {statusMode ? <p>{dialog.branch.name}. {deactivate ? 'Semua sesi akuntan cabang ini akan berakhir. Data akuntansi historis tetap tersedia.' : 'Akuntan cabang ini dapat masuk kembali jika akun aktif.'}</p>
        : <div className="grid gap-3">
          <label>Kode cabang<input className={'mt-1 w-full ' + field} value={code} onChange={(event) => setCode(event.target.value)} required maxLength={20} pattern="[A-Za-z0-9][A-Za-z0-9_-]*" /></label>
          <label>Nama cabang<input className={'mt-1 w-full ' + field} value={name} onChange={(event) => setName(event.target.value)} required maxLength={100} /></label>
          <label>Alamat<textarea className={'mt-1 w-full py-2 ' + field} value={address} onChange={(event) => setAddress(event.target.value)} maxLength={2000} /></label>
        </div>}
      {error && <p role="alert" className="text-rose-700">{error}</p>}
      <div className="flex justify-end gap-3">
        <button type="button" disabled={busy} onClick={onClose} className={field}>Batal</button>
        <button type="submit" disabled={busy || (!statusMode && (!code.trim() || !name.trim()))}
          className={deactivate ? 'rounded-lg bg-rose-700 px-4 py-2 text-white disabled:opacity-50' : action}>
          {busy ? 'Menyimpan…' : statusMode ? deactivate ? 'Nonaktifkan' : 'Aktifkan' : 'Simpan'}
        </button>
      </div>
    </form>
  </Modal>;
}
