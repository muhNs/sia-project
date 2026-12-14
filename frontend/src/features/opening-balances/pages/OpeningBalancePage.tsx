import axios from 'axios';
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
  const { accounts, isLoading: accountsLoading, error: accountsError } = useOpeningBalanceAccounts();
  const form = useOpeningBalanceForm(accounts);
  const { loadLines } = form;
  const [openingDate, setOpeningDate] = useState(localDate());
  const [description, setDescription] = useState('Saldo awal penggunaan sistem');
  const [current, setCurrent] = useState<OpeningBalance | null>(null);
  const [loadingBalance, setLoadingBalance] = useState(true);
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
        setError('');
        applyOpeningBalance(await getOpeningBalance(controller.signal));
      } catch (loadError) {
        if (!controller.signal.aborted) setError(errorMessage(loadError));
      } finally {
        if (!controller.signal.aborted) setLoadingBalance(false);
      }
    }
    void load();
    return () => controller.abort();
  }, [applyOpeningBalance]);

  const posted = current?.status === 'POSTED';
  const canSubmit = Boolean(
    openingDate
    && description.trim()
    && form.filledCount >= 2
    && form.summary.isBalanced
    && !accountsLoading
    && !loadingBalance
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
      setCurrent(saved);

      const result = await postOpeningBalance(saved.journalId);
      applyOpeningBalance(result);
      setNotice(`Saldo awal ${result.transactionCode} berhasil disimpan dan diposting ke buku besar.`);
    } catch (submitError) {
      if (axios.isAxiosError(submitError) && submitError.response?.status === 409) {
        const latest = await getOpeningBalance().catch(() => null);
        if (latest) applyOpeningBalance(latest);
        setError('Saldo awal sudah dibuat oleh proses lain. Data terbaru telah dimuat ulang.');
      } else {
        setError(errorMessage(submitError));
      }
    } finally {
      setBusy(false);
    }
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
        action="/api/v1/opening-balance"
        method="post"
        className="space-y-5"
        aria-busy={busy || accountsLoading || loadingBalance}
        onSubmit={(event) => void submitOpeningBalance(event)}
      >
        <OpeningBalanceHeader
          canSubmit={canSubmit}
          busy={busy}
          posted={posted}
          onReset={() => {
            form.reset();
            setNotice('');
            setError('');
          }}
          onImport={(file) => void importFromExcelCsv(file)}
        />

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

        <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_285px]">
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
        </div>
      </form>
    </main>
  );
}
