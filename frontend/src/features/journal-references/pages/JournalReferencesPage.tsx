import { useCallback, useState } from 'react';
import { Upload } from 'lucide-react';
import { PageShell } from '@/components/layout/PageShell';
import { Modal } from '@/components/ui/Modal';
import { useAuth } from '@/features/auth/authContext';
import { useBranchScope } from '@/features/branches/hooks/useBranchScope';
import { UserPagination } from '@/features/users/components/UserPagination';
import { UserStatusBadge } from '@/features/users/components/UserStatusBadge';
import { useApiRead } from '@/shared/api/useApiRead';
import { errorMessage } from '@/shared/api/http';
import { changeReferenceStatus, getReference, getReferences } from '../api/reference.api';
import { ReferenceImportDialog } from '../components/ReferenceImportDialog';
import { ReferenceLines } from '../components/ReferenceLines';
import type { ReferenceMetadata, ReferenceQuery } from '../types/reference.types';

const field = 'min-h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm focus:ring-2 focus:ring-indigo-200';
const initialQuery = { search: '', status: 'ALL', dateFrom: '', dateTo: '', page: 1, pageSize: 10 } satisfies ReferenceQuery;

export function JournalReferencesPage() {
  const { user } = useAuth();
  const { branchId, branches } = useBranchScope();
  const admin = user?.role === 'ADMIN';
  const [query, setQuery] = useState<ReferenceQuery>(initialQuery);
  const [importOpen, setImportOpen] = useState(false);
  const [detail, setDetail] = useState<ReferenceMetadata>();
  const [statusTarget, setStatusTarget] = useState<ReferenceMetadata>();
  const [notice, setNotice] = useState('');
  const invalidDates = !!query.dateFrom && !!query.dateTo && query.dateFrom > query.dateTo;
  const load = useCallback(async (signal: AbortSignal) => !invalidDates
    ? getReferences({ ...query, branchId: admin ? branchId : undefined }, signal) : null,
  [query, branchId, admin, invalidDates]);
  const { data, loading, error, reload } = useApiRead(load);
  const columnLabels = admin ? ['Kode Referensi', 'Tanggal', 'Sumber File', 'Status', 'Cabang']
    : ['Kode Referensi', 'Tanggal', 'Deskripsi', 'Sumber File', 'Status', 'Aksi'];

  function setFilter(patch: ReferenceQuery) {
    setQuery((current) => ({ ...current, ...patch, page: 1 }));
  }

  return <PageShell title="Referensi Jurnal" action={!admin && <button type="button"
    className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white"
    onClick={() => setImportOpen(true)}><Upload className="size-4" aria-hidden="true" /> Impor Excel / CSV</button>}>
    {notice && <p role="status" className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">{notice}</p>}
    <div className="flex flex-wrap items-end gap-3">
      <label className="grid gap-1 text-sm">Pencarian<input type="search" className={field} maxLength={100}
        placeholder="Kode jurnal atau nama file" value={query.search ?? ''} onChange={(event) => setFilter({ search: event.target.value })} /></label>
      <label className="grid gap-1 text-sm">Status<select className={field} value={query.status} onChange={(event) => setFilter({ status: event.target.value as ReferenceQuery['status'] })}>
        <option value="ALL">Semua status</option><option value="ACTIVE">Aktif</option><option value="INACTIVE">Nonaktif</option>
      </select></label>
      <label className="grid gap-1 text-sm">Tanggal mulai<input className={field} type="date" value={query.dateFrom ?? ''} onChange={(event) => setFilter({ dateFrom: event.target.value })} /></label>
      <label className="grid gap-1 text-sm">Tanggal akhir<input className={field} type="date" value={query.dateTo ?? ''} onChange={(event) => setFilter({ dateTo: event.target.value })} /></label>
      <label className="grid gap-1 text-sm">Per halaman<select className={field} value={query.pageSize} onChange={(event) => setFilter({ pageSize: Number(event.target.value) })}>
        {[10, 25, 50, 100].map((size) => <option key={size}>{size}</option>)}
      </select></label>
    </div>
    {invalidDates && <p role="alert" className="text-sm text-rose-700">Tanggal akhir harus sama dengan atau setelah tanggal mulai.</p>}
    {loading && !invalidDates && <p role="status" className="text-sm text-slate-600">Memuat referensi…</p>}
    {error && <p role="alert" className="text-sm text-rose-700">{error} <button className="underline" onClick={reload}>Coba lagi</button></p>}
    {data && <div className="space-y-3">
      {data.items.length ? <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
        <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
          <caption className="sr-only">Daftar referensi jurnal</caption>
          <thead className="bg-slate-50 text-xs font-semibold uppercase text-slate-600"><tr>{columnLabels.map((label) =>
            <th scope="col" key={label} className="whitespace-nowrap px-4 py-3">{label}</th>)}</tr></thead>
          <tbody className="divide-y divide-slate-100">{data.items.map((item) => {
            const branch = branches.find((entry) => entry.id === item.branchId);
            return <tr key={item.id} className="text-slate-700">
              <td className="px-4 py-3 font-semibold">{item.sourceJournalCode}</td>
              <td className="whitespace-nowrap px-4 py-3">{item.transactionDate ?? '—'}</td>
              {!admin && <td className="min-w-40 px-4 py-3">{item.description}</td>}
              <td className="px-4 py-3"><span title={item.sourceFilename} className="block max-w-48 truncate">{item.sourceFilename}</span></td>
              <td className="px-4 py-3"><UserStatusBadge status={item.status} /></td>
              {admin ? <td className="whitespace-nowrap px-4 py-3">{branch ? branch.code + ' · ' + branch.name : 'Cabang #' + item.branchId}</td>
                : <td className="px-4 py-3"><div className="flex gap-3 whitespace-nowrap text-indigo-700">
                  <button className="hover:underline" onClick={() => setDetail(item)} aria-label={'Lihat ' + item.sourceJournalCode}>Lihat</button>
                  <button className="hover:underline" onClick={() => setStatusTarget(item)}>{item.status === 'ACTIVE' ? 'Nonaktifkan' : 'Aktifkan'}</button>
                </div></td>}
            </tr>;
          })}</tbody>
        </table>
      </div> : <p className="rounded-xl border border-dashed border-slate-300 bg-white p-6 text-sm text-slate-600">
        {query.search || query.dateFrom || query.dateTo || query.status !== 'ALL'
          ? 'Tidak ada referensi yang sesuai dengan filter.' : 'Belum ada referensi jurnal. AI Agent tetap dapat digunakan dengan CoA.'}
      </p>}
      <div className="flex flex-wrap items-center justify-between gap-3 text-sm text-slate-600">
        <span>{data.total} hasil</span>
        <UserPagination page={data.page} totalPages={Math.max(1, Math.ceil(data.total / data.pageSize))} onPageChange={(page) => setQuery({ ...query, page })} />
      </div>
    </div>}
    {importOpen && !admin && <ReferenceImportDialog onClose={() => setImportOpen(false)} onSuccess={(result) => {
      setImportOpen(false);
      setNotice(result.inserted + ' ditambahkan, ' + result.skipped + ' dilewati, ' + result.inactiveDuplicates + ' duplikat nonaktif.');
      reload();
    }} />}
    {detail && !admin && <ReferenceDetailDialog item={detail} close={() => setDetail(undefined)} />}
    {statusTarget && !admin && <StatusDialog item={statusTarget} close={() => setStatusTarget(undefined)} onComplete={() => {
      setStatusTarget(undefined);
      setNotice('Status referensi diperbarui.');
      reload();
    }} />}
  </PageShell>;
}

function ReferenceDetailDialog({ item, close }: { item: ReferenceMetadata; close: () => void }) {
  const { user } = useAuth();
  const load = useCallback((signal: AbortSignal) => getReference(item.id, signal), [item.id]);
  const { data, loading, error, reload } = useApiRead(load);
  return <Modal open title={item.sourceJournalCode} onClose={close}>
    <div className="space-y-3 text-sm">
      {loading && <p role="status">Memuat detail referensi…</p>}
      {error && <p role="alert" className="text-rose-700">{error} <button className="underline" onClick={reload}>Coba lagi</button></p>}
      {data && <>
        <p className="font-medium">{data.description}</p>
        <dl className="grid gap-2 rounded-lg bg-slate-50 p-3 sm:grid-cols-2">
          <div><dt className="text-slate-500">Tanggal</dt><dd>{data.transactionDate ?? '—'}</dd></div>
          <div><dt className="text-slate-500">Sumber</dt><dd className="break-all">{data.sourceFilename}{data.sourceSheet && ' · ' + data.sourceSheet}</dd></div>
          <div><dt className="text-slate-500">Cabang</dt><dd>{user?.branch?.name ?? data.branchId}</dd></div>
          <div><dt className="text-slate-500">Status</dt><dd><UserStatusBadge status={data.status} /></dd></div>
          <div><dt className="text-slate-500">Diimpor</dt><dd>{new Date(data.createdAt).toLocaleString('id-ID', { timeZone: 'Asia/Jakarta' })}</dd></div>
          <div><dt className="text-slate-500">Diperbarui</dt><dd>{new Date(data.updatedAt).toLocaleString('id-ID', { timeZone: 'Asia/Jakarta' })}</dd></div>
        </dl>
        {!data.accountsValid && <p role="status" className="rounded-lg bg-amber-50 p-3 text-amber-900">Ada akun yang hilang atau nonaktif.</p>}
        <ReferenceLines lines={data.lines} historical />
      </>}
    </div>
  </Modal>;
}

function StatusDialog({ item, close, onComplete }: { item: ReferenceMetadata; close: () => void; onComplete: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const deactivate = item.status === 'ACTIVE';
  async function submit() {
    if (busy) return;
    setBusy(true);
    setError('');
    try { await changeReferenceStatus(item.id, deactivate ? 'INACTIVE' : 'ACTIVE'); onComplete(); }
    catch (error) { setError(errorMessage(error)); }
    finally { setBusy(false); }
  }
  return <Modal open title={deactivate ? 'Nonaktifkan referensi?' : 'Aktifkan referensi?'} description={item.sourceJournalCode}
    onClose={close} dismissible={!busy} maxWidthClass="sm:max-w-lg">
    <p className="text-sm">{deactivate ? 'AI Agent akan berhenti menggunakan contoh jurnal ini.' : 'AI Agent dapat menggunakan contoh jurnal ini setelah akun dan versi referensi divalidasi.'}</p>
    {error && <p role="alert" className="mt-3 text-sm text-rose-700">{error}</p>}
    <div className="mt-4 flex justify-end gap-3">
      <button type="button" disabled={busy} onClick={close} className="rounded-lg border border-slate-300 px-4 py-2 text-sm">Batal</button>
      <button type="button" disabled={busy} onClick={() => void submit()} className={'rounded-lg px-4 py-2 text-sm text-white disabled:opacity-50 ' + (deactivate ? 'bg-rose-700' : 'bg-indigo-600')}>
        {busy ? 'Memproses…' : deactivate ? 'Nonaktifkan' : 'Aktifkan'}
      </button>
    </div>
  </Modal>;
}
