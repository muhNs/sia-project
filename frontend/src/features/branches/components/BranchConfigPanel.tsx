import { useCallback, useState, type FormEvent } from 'react';
import { Modal } from '@/components/ui/Modal';
import { fetchAccountOptions, type AccountOption } from '@/shared/api/accounts';
import { useApiRead } from '@/shared/api/useApiRead';
import { errorMessage } from '@/shared/api/http';
import { getAccountingConfig, saveAccountingConfig } from '../api/branch.api';
import type { AccountingConfig } from '../types/branch.types';

export function BranchConfigPanel({ branchId, editable }: { branchId: number; editable: boolean }) {
  const load = useCallback(async (signal: AbortSignal) => {
    const [config, options] = await Promise.all([
      getAccountingConfig(branchId, signal),
      fetchAccountOptions('ACTIVE', editable ? undefined : branchId, signal),
    ]);
    return { config, assets: options.filter((account) => account.category === 'ASSET') };
  }, [branchId, editable]);
  const { data, loading, error, reload } = useApiRead(load);
  return <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-4">
    <h2 className="text-base font-semibold text-slate-900">Konfigurasi Akuntansi</h2>
    {loading && <p role="status">Memuat konfigurasi…</p>}
    {error && <p role="alert" className="text-rose-700">{error} <button onClick={reload} className="underline">Coba lagi</button></p>}
    {data && <ConfigForm {...data} branchId={branchId} editable={editable} reload={reload} />}
  </section>;
}

function ConfigForm({ config, assets, branchId, editable, reload }: {
  config: AccountingConfig; assets: AccountOption[]; branchId: number; editable: boolean; reload: () => void;
}) {
  const [form, setForm] = useState(config);
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const lists = [
    ['journalCashBankAccountCodes', 'Akun kas/bank untuk nomor jurnal'],
    ['dashboardCashAccountCodes', 'Akun kas untuk Dashboard'],
  ] as const;

  async function save() {
    if (busy) return;
    setError('');
    setNotice('');
    setBusy(true);
    try {
      const { data, impact } = await saveAccountingConfig(branchId, form);
      setForm(data);
      setConfirm(false);
      setNotice(impact ? 'Konfigurasi disimpan. Tampilan Dashboard periode sebelumnya dapat berubah.' : 'Konfigurasi disimpan.');
    } catch (error) { setError(errorMessage(error)); }
    finally { setBusy(false); }
  }

  function requestSave(event: FormEvent) {
    event.preventDefault();
    setError('');
    setConfirm(true);
  }

  return <form className="space-y-4" onSubmit={requestSave}>
    {notice && <p role="status" className="text-emerald-700">{notice}</p>}
    <div className="grid gap-4 sm:grid-cols-2">{lists.map(([key, label]) => {
      const codes = form[key];
      const missing = codes.filter((code) => !assets.some((account) => account.accountCode === code));
      return <fieldset key={key} className="min-w-0 rounded-lg border border-slate-200 p-3">
        <legend className="px-1 font-semibold">{label}</legend>
        <div className="max-h-48 space-y-2 overflow-auto">
          {!codes.length && <p className="text-slate-500">Belum ada akun yang dipilih.</p>}
          {editable && !assets.length && <p className="text-amber-800">Tambahkan akun aset aktif melalui CoA.</p>}
          {assets.filter((account) => editable || codes.includes(account.accountCode)).map((account) => <label key={account.accountId} className="flex items-center gap-2">
            <input type="checkbox" disabled={!editable} checked={codes.includes(account.accountCode)}
              onChange={(event) => setForm({ ...form, [key]: event.target.checked ? [...codes, account.accountCode] : codes.filter((code) => code !== account.accountCode) })} />
            <span>{account.accountCode} · {account.accountName}</span>
          </label>)}
          {missing.map((code) => <div key={code} className="flex gap-2 text-amber-800">
            <span>{code} · Tidak tersedia sebagai aset aktif</span>
            {editable && <button type="button" className="underline" onClick={() => setForm({ ...form, [key]: codes.filter((item) => item !== code) })}>Lepas</button>}
          </div>)}
        </div>
      </fieldset>;
    })}</div>
    <label className="block font-medium">Tanggal awal cakupan Dashboard
      {editable ? <input type="date" className="mt-1 block rounded-lg border border-slate-300 px-3 py-2"
        value={form.dashboardCoverageStart ?? ''} onChange={(event) => setForm({ ...form, dashboardCoverageStart: event.target.value || null })} />
        : <span className="mt-1 block font-normal">{form.dashboardCoverageStart ?? 'Awal observasi'}</span>}
    </label>
    <p className="text-slate-500">Tanggal ini menentukan awal data yang dicakup Dashboard. Kosongkan untuk memakai awal observasi.</p>
    {editable && <button className="rounded-lg bg-indigo-600 px-4 py-2 font-semibold text-white" type="submit">Simpan konfigurasi</button>}
    {confirm && <Modal open title="Simpan konfigurasi?" onClose={() => setConfirm(false)} dismissible={!busy} maxWidthClass="sm:max-w-lg">
      <p className="text-sm">Perubahan pilihan akun atau tanggal cakupan dapat memengaruhi Dashboard periode sebelumnya.</p>
      {error && <p role="alert" className="mt-3 text-sm text-rose-700">{error} <button type="button" className="underline" onClick={reload}>Muat ulang konfigurasi</button></p>}
      <div className="mt-4 flex justify-end gap-3"><button type="button" disabled={busy} onClick={() => setConfirm(false)} className="rounded-lg border border-slate-300 px-4 py-2">Batal</button>
        <button type="button" disabled={busy} onClick={() => void save()} className="rounded-lg bg-indigo-600 px-4 py-2 text-white disabled:opacity-50">{busy ? 'Menyimpan…' : 'Simpan'}</button></div>
    </Modal>}
  </form>;
}
