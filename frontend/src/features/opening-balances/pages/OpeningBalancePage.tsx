import { Link } from 'react-router-dom';
import { Modal } from '@/components/ui/Modal';
import { useAuth } from '@/features/auth/authContext';
import { useBranchScope } from '@/features/branches/hooks/useBranchScope';
import { useApiRead } from '@/shared/api/useApiRead';
import { formatLedgerCurrency } from '@/features/ledger/ledger.format';
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { localDate } from '@/shared/money';
import {
  createOpeningBalance,
  getOpeningBalance,
  postOpeningBalance,
  updateOpeningBalance,
} from '../api/openingBalance.api';
import { OpeningBalanceHeader } from '../components/OpeningBalanceHeader';
import { OpeningBalanceMetaForm } from '../components/OpeningBalanceMetaForm';
import { OpeningBalanceSearch } from '../components/OpeningBalanceSearch';
import { OpeningBalanceSummary } from '../components/OpeningBalanceSummary';
import { OpeningBalanceTable } from '../components/OpeningBalanceTable';
import { useOpeningBalanceAccounts } from '../hooks/useOpeningBalanceAccounts';
import {
  useOpeningBalanceForm,
  type OpeningBalanceGroupFilter,
} from '../hooks/useOpeningBalanceForm';
import { parseOpeningBalanceCsv } from '../openingBalanceImport';
import type { OpeningBalance } from '../types/openingBalance.types';

function errorMessage(error: unknown): string {
  return error instanceof Error && error.message ? error.message : 'Gagal memproses saldo awal.';
}

export function OpeningBalancePage() {
  const { user } = useAuth();
  const { branchId } = useBranchScope();
  return user?.role === 'ADMIN' ? <ReadOpeningBalance branchId={branchId} /> : <OpeningBalanceEditor />;
}

function ReadOpeningBalance({ branchId }: { branchId?: number }) {
  const load = useCallback((signal: AbortSignal) => getOpeningBalance(signal, branchId), [branchId]);
  const { data, error, loading, reload } = useApiRead(load);
  return <main className="min-w-0 flex-1 space-y-4 overflow-y-auto p-4 text-sm sm:p-6">
    {loading && <p role="status">Memuat saldo awal…</p>}
    {error && <p role="alert" className="text-rose-700">{error} <button className="underline" onClick={reload}>Coba lagi</button></p>}
    {data === null && <p className="rounded-xl border border-slate-200 bg-white p-5">Belum ada saldo awal untuk cabang ini.</p>}
    {data && <OpeningBalanceSnapshot balance={data} />}
  </main>;
}

function OpeningBalanceSnapshot({ balance }: { balance: OpeningBalance }) {
  return <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-4 text-sm">
    <div><p className="font-semibold">{balance.transactionCode} · {balance.openingDate}</p><p>{balance.description}</p>
      <span className={balance.status === 'POSTED' ? 'text-emerald-700' : 'text-amber-800'}>{balance.status}</span></div>
    <div className="overflow-x-auto"><table className="min-w-full text-left">
      <caption className="sr-only">Rincian saldo awal tersimpan</caption>
      <thead className="bg-slate-50"><tr><th scope="col" className="p-2">Kode akun</th><th scope="col" className="p-2 text-right">Debit</th><th scope="col" className="p-2 text-right">Kredit</th></tr></thead>
      <tbody className="divide-y divide-slate-100">{balance.lines.map((line) => <tr key={line.accountCode}>
        <td className="p-2">{line.accountCode}</td><td className="whitespace-nowrap p-2 text-right tabular-nums">{formatLedgerCurrency(line.debit)}</td>
        <td className="whitespace-nowrap p-2 text-right tabular-nums">{formatLedgerCurrency(line.credit)}</td></tr>)}</tbody>
      <tfoot><tr className="border-t border-slate-200 font-semibold"><th scope="row" className="p-2">Total</th>
        <td className="whitespace-nowrap p-2 text-right tabular-nums">{formatLedgerCurrency(balance.totalDebit)}</td>
        <td className="whitespace-nowrap p-2 text-right tabular-nums">{formatLedgerCurrency(balance.totalCredit)}</td></tr></tfoot>
    </table></div>
  </section>;
}

function OpeningBalanceEditor() {
  const { accounts, isLoading: accountsLoading, error: accountsError } = useOpeningBalanceAccounts();
  const form = useOpeningBalanceForm(accounts);
  const { loadLines } = form;
  const [openingDate, setOpeningDate] = useState(localDate());
  const [description, setDescription] = useState('Saldo awal penggunaan sistem');
  const [current, setCurrent] = useState<OpeningBalance | null>(null);
  const [loadingBalance, setLoadingBalance] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [revision, setRevision] = useState(0);
  const [confirmation, setConfirmation] = useState<'reset' | 'post'>();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');

  const applyOpeningBalance = useCallback((balance: OpeningBalance | null) => {
    setCurrent(balance);
    if (!balance) return;
    setOpeningDate(balance.openingDate);
    setDescription(balance.description);
    loadLines(balance.lines);
  }, [loadLines]);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        setLoadingBalance(true);
        setLoadError('');
        const result = await getOpeningBalance(controller.signal);
        if (!controller.signal.aborted) applyOpeningBalance(result);
      } catch (loadError) {
        if (!controller.signal.aborted) setLoadError(errorMessage(loadError));
      } finally {
        if (!controller.signal.aborted) setLoadingBalance(false);
      }
    }
    void load();
    return () => controller.abort();
  }, [applyOpeningBalance, revision]);

  const posted = current?.status === 'POSTED';
  const savedLines = current?.lines ?? [];
  const formLines = form.getPayloadLines();
  const unavailableCodes = savedLines.filter((line) => !accounts.some((account) => account.code === line.accountCode));
  const dirty = openingDate !== (current?.openingDate ?? localDate()) || description !== (current?.description ?? 'Saldo awal penggunaan sistem')
    || savedLines.length !== formLines.length || formLines.some((line) => !savedLines.some((saved) =>
      saved.accountCode === line.accountCode && saved.debit === line.debit && saved.credit === line.credit));
  const canSubmit = Boolean(
    openingDate
    && description.trim()
    && form.filledCount >= 2
    && form.summary.isBalanced
    && !accountsLoading
    && !loadingBalance
    && !loadError
    && !accountsError
    && !posted,
  );

  async function submitOpeningBalance(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canSubmit || busy) return;

    setBusy(true);
    setError('');
    setNotice('');
    try {
      const payload = {
        openingDate,
        description: description.trim(),
        lines: form.getPayloadLines(),
      };
      const saved = current?.status === 'DRAFT'
        ? await updateOpeningBalance(current.journalId, payload)
        : await createOpeningBalance(payload);
      applyOpeningBalance(saved);
      setNotice(`Saldo awal ${saved.transactionCode} disimpan sebagai draft.`);
    } catch (submitError) {
      const latest = !current ? await getOpeningBalance().catch(() => null) : null;
      if (latest) setCurrent(latest);
      setError(errorMessage(submitError));
    } finally {
      setBusy(false);
    }
  }

  async function postDraft() {
    if (busy || current?.status !== 'DRAFT' || dirty) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const result = await postOpeningBalance(current.journalId);
      applyOpeningBalance(result);
      setConfirmation(undefined);
      setNotice('Saldo awal ' + result.transactionCode + ' berhasil diposting.');
    } catch (error) {
      const latest = await getOpeningBalance().catch(() => null);
      if (latest?.status === 'POSTED') {
        applyOpeningBalance(latest);
        setConfirmation(undefined);
        setNotice('Saldo awal ' + latest.transactionCode + ' sudah diposting.');
      } else {
        setError(errorMessage(error));
      }
    } finally { setBusy(false); }
  }

  function resetLocal() {
    if (current) applyOpeningBalance(current);
    else { form.reset(); setOpeningDate(localDate()); setDescription('Saldo awal penggunaan sistem'); }
    setConfirmation(undefined);
    setNotice('');
    setError('');
  }

  async function importFromExcelCsv(file: File) {
    setError('');
    setNotice('');
    try {
      const lines = parseOpeningBalanceCsv(
        await file.text(),
        new Set(accounts.map((account) => account.code)),
      );
      form.loadLines(lines);
      setNotice(`${lines.length} akun berhasil diimpor dari ${file.name}. Periksa saldo sebelum memposting.`);
    } catch (importError) {
      setError(errorMessage(importError));
    }
  }

  return (
    <main className="min-w-0 flex-1 overflow-y-auto bg-[#F8F9FA] p-4 sm:p-6">
      <form
        className="space-y-5"
        aria-busy={busy || accountsLoading || loadingBalance}
        onSubmit={(event) => void submitOpeningBalance(event)}
      >
        {!posted && !loadError && <OpeningBalanceHeader
          canSubmit={canSubmit}
          busy={busy}
          posted={posted}
          canPost={current?.status === 'DRAFT' && !dirty}
          onPost={() => { setError(''); setConfirmation('post'); }}
          onReset={() => { if (dirty) setConfirmation('reset'); }}
          onImport={(file) => void importFromExcelCsv(file)}
        />}

        {notice && (
          <div role="status" aria-live="polite" className="flex justify-between gap-3 rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-800">
            <span>{notice}</span>
            <button type="button" onClick={() => setNotice('')} aria-label="Tutup pemberitahuan" className="font-bold">×</button>
          </div>
        )}
        {(error || accountsError) && (
          <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">
            {error || accountsError}
          </p>
        )}
        {(accountsLoading || loadingBalance) && (
          <p role="status" className="rounded-lg border border-blue-100 bg-blue-50 p-3 text-xs text-blue-700">
            Memuat saldo awal dan akun CoA aktif…
          </p>
        )}

        {loadError && <p role="alert" className="text-sm text-rose-700">{loadError} <button type="button" className="underline" onClick={() => setRevision(revision + 1)}>Coba lagi</button></p>}
        {!current && !loadingBalance && !loadError && <p className="text-sm text-slate-600">Belum ada saldo awal. Isi akun dan saldo untuk membuat draft.</p>}
        {!posted && !accountsLoading && !accountsError && !accounts.length && <p className="text-sm text-amber-800">Saldo awal memerlukan akun aset, liabilitas, atau ekuitas aktif. <Link to="/coa" className="underline">Buka CoA</Link></p>}
        {!posted && !accountsLoading && !accountsError && !!unavailableCodes.length && <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
          Akun {unavailableCodes.map((line) => line.accountCode).join(', ')} pada draft tersimpan sudah tidak tersedia. Tinjau ulang saldo dengan akun aktif sebelum menyimpan perubahan.
        </p>}
        {posted && current && <OpeningBalanceSnapshot balance={current} />}
        {!posted && !loadError && !loadingBalance && <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_285px]">
          <div className="min-w-0 space-y-5">
            <OpeningBalanceMetaForm
              openingDate={openingDate}
              description={description}
              readOnly={posted || busy}
              onDateChange={(value) => {
                setOpeningDate(value);
                setNotice('');
              }}
              onDescriptionChange={(value) => {
                setDescription(value);
                setNotice('');
              }}
            />

            <section aria-labelledby="opening-accounts-heading" className="min-w-0 space-y-4 rounded-xl border border-[#e6eaf2] bg-white p-4">
              <div className="flex flex-wrap items-end justify-between gap-2">
                <div>
                  <h2 id="opening-accounts-heading" className="text-sm font-semibold text-slate-800">Akun dari Chart of Accounts</h2>
                  <p className="mt-1 text-[11px] text-slate-400">{accounts.length} akun aktif kategori Aset, Liabilitas, dan Ekuitas.</p>
                </div>
                {current && <span className="rounded-full bg-slate-100 px-2.5 py-1 text-[10px] font-semibold text-slate-600">{current.status}</span>}
              </div>

              <search className="grid gap-3 md:grid-cols-2">
                <OpeningBalanceSearch value={form.search} onChange={form.setSearch} />
                <label className="block min-w-0 text-xs font-medium text-slate-600">
                  Kelompok akun
                  <select
                    name="accountGroup"
                    value={form.group}
                    onChange={(event) => form.setGroup(event.target.value as OpeningBalanceGroupFilter)}
                    className="mt-1.5 block h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-700 outline-none focus-visible:border-indigo-500 focus-visible:ring-2 focus-visible:ring-indigo-100"
                  >
                    <option value="ALL">Semua kelompok</option>
                    <option value="ASSET">Aset</option>
                    <option value="LIABILITY">Liabilitas</option>
                    <option value="EQUITY">Ekuitas</option>
                  </select>
                </label>
              </search>

              <p id="opening-amount-help" className="text-[11px] leading-5 text-slate-500">
                Ketik nominal tanpa pemisah; tampilan akan diformat otomatis. Saat satu sisi diisi, sisi lawan pada akun yang sama dikosongkan dan dikunci.
              </p>
              <OpeningBalanceTable
                rows={form.visibleRows}
                onChange={form.updateRow}
                readOnly={posted || busy}
              />
            </section>
          </div>
          <OpeningBalanceSummary summary={form.summary} count={form.filledCount} status={current?.status} />
        </div>}
      </form>
      {confirmation && <Modal open title={confirmation === 'post' ? 'Posting saldo awal?' : 'Reset perubahan form?'}
        maxWidthClass="sm:max-w-lg" dismissible={!busy} onClose={() => setConfirmation(undefined)}>
        <p className="text-sm">{confirmation === 'post' ? 'Saldo awal yang sudah diposting terkunci dan masuk ke buku besar.' : 'Form akan kembali ke data terakhir yang tersimpan.'}</p>
        {error && <p role="alert" className="mt-2 text-sm text-rose-700">{error}</p>}
        <div className="mt-4 flex justify-end gap-3 text-sm"><button disabled={busy} type="button" onClick={() => setConfirmation(undefined)}>Batal</button>
          <button disabled={busy} type="button" className="rounded-lg bg-indigo-600 px-4 py-2 text-white disabled:opacity-50"
            onClick={confirmation === 'post' ? () => void postDraft() : resetLocal}>{busy ? 'Memproses…' : confirmation === 'post' ? 'Posting' : 'Reset form'}</button>
        </div>
      </Modal>}
    </main>
  );
}
