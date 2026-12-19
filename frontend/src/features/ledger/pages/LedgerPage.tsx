import { BookOpenCheck, FileDown, Info } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { useBranchScope } from '@/features/branches/hooks/useBranchScope';
import { localDate } from '@/shared/money';
import { useSearchParams } from 'react-router-dom';
import { useAuth } from '@/features/auth/authContext';
import { getApiErrorMessage } from '@/lib/http';
import { downloadCsv } from '@/shared/csv';
import { JournalDetailDialog } from '@/features/journals/components/JournalDetailDialog';
import { getJournal } from '@/features/journals/api/journal.api';
import type { Journal } from '@/features/journals/types/journal.types';
import { LedgerFilters } from '../components/LedgerFilters';
import { LedgerPagination } from '../components/LedgerPagination';
import { LedgerSummary } from '../components/LedgerSummary';
import { LedgerTable } from '../components/LedgerTable';
import { useLedger } from '../hooks/useLedger';
import { useLedgerAccounts } from '../hooks/useLedgerAccounts';
import { getLedgerExport } from '../api/ledger.api';
import { ledgerCsvFilename, ledgerToCsv } from '../ledger.export';
import { getLedgerFilterError } from '../ledger.validation';
import type { LedgerFilters as LedgerFilterValue } from '../types/ledger.types';

function getCurrentMonthRange() {
  const today = localDate();

  return {
    dateFrom: today.slice(0, 7) + '-01',
    dateTo: today,
  };
}

export function LedgerPage() {
  const { user } = useAuth();
  const { branchId } = useBranchScope();
  const [searchParams] = useSearchParams();
  const { accounts, isLoading: accountLoading, error: accountError } = useLedgerAccounts(branchId);
  const [filters, setFilters] = useState<LedgerFilterValue>(() => {
    const urlBranch = searchParams.get('branchId');
    const accountCode = !urlBranch || urlBranch === String(branchId) ? searchParams.get('accountCode') ?? '' : '';
    const asOf = searchParams.get('asOf') ?? '';
    const linkedFilters = { accountCode, dateFrom: `${asOf.slice(0, 7)}-01`, dateTo: asOf };
    const initial = getLedgerFilterError(linkedFilters) ? { accountCode: '', ...getCurrentMonthRange() } : linkedFilters;
    return {
      ...initial,
      branchId,
      page: 1,
      pageSize: 25,
    };
  });
  const [journalDetailId, setJournalDetailId] = useState<number | null>(null);
  const [journalDetail, setJournalDetail] = useState<Journal | null>(null);
  const [journalError, setJournalError] = useState('');
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState('');
  const [exportNotice, setExportNotice] = useState('');
  const exportRequest = useRef<AbortController>(null);
  useEffect(() => () => exportRequest.current?.abort(), []);

  const { data, isLoading, error } = useLedger(filters);
  const selectedAccount = accounts.find((account) => account.code === filters.accountCode);
  const visibleError = accountError || error || journalError || exportError;
  const canExport = (user?.role === 'ADMIN' || user?.role === 'ACCOUNTANT')
    && Boolean(selectedAccount && data) && !getLedgerFilterError(filters) && !isLoading;

  async function exportCsv() {
    if (!canExport || exportRequest.current) return;
    // The screen applies filters immediately. Snapshot them before awaiting the API.
    const appliedFilters = { ...filters };
    const controller = new AbortController();
    exportRequest.current = controller;
    setExporting(true);
    setExportError('');
    setExportNotice('');
    try {
      const ledger = await getLedgerExport(appliedFilters, controller.signal);
      if (controller.signal.aborted) return;
      downloadCsv(ledgerToCsv(ledger), ledgerCsvFilename(ledger));
      setExportNotice(`${ledger.entries.length} transaksi akun ${ledger.account.code} diekspor untuk periode ${ledger.period.dateFrom} hingga ${ledger.period.dateTo}.`);
    } catch (requestError) {
      if (!controller.signal.aborted) setExportError(getApiErrorMessage(requestError, 'Gagal mengekspor buku besar. Silakan coba lagi.'));
    } finally {
      exportRequest.current = null;
      setExporting(false);
    }
  }

  useEffect(() => {
    if (journalDetailId === null) return;
    const controller = new AbortController();

    getJournal(journalDetailId, controller.signal, branchId)
      .then((journal) => {
        if (!controller.signal.aborted) setJournalDetail(journal);
      })
      .catch((requestError: unknown) => {
        if (!controller.signal.aborted) {
          setJournalDetailId(null);
          setJournalError(requestError instanceof Error ? requestError.message : 'Gagal memuat detail jurnal.');
        }
      });

    return () => controller.abort();
  }, [journalDetailId, branchId]);

  function closeJournalDetail() {
    setJournalDetailId(null);
    setJournalDetail(null);
  }

  function openJournalDetail(journalId: number) {
    setJournalError('');
    setJournalDetail(null);
    setJournalDetailId(journalId);
  }

  return (
    <main className="flex-1 min-w-0 overflow-y-auto custom-scrollbar bg-[#F8F9FA] p-4 sm:p-6 space-y-6">
      <LedgerFilters
        accounts={accounts}
        value={filters}
        accountLoading={accountLoading}
        onChange={setFilters}
      />

      <div className="flex flex-wrap items-center justify-end gap-3">
        <button
          type="button"
          onClick={() => void exportCsv()}
          disabled={!canExport || exporting}
          aria-busy={exporting}
          className="inline-flex items-center justify-center gap-2 rounded-lg border border-[#cfd5ee] bg-white px-3.5 py-2.5 text-xs font-semibold text-[#304cff] hover:bg-blue-50 focus-visible:outline-[3px] focus-visible:outline-[#a3b0ff] disabled:cursor-not-allowed disabled:opacity-40"
        >
          <FileDown size={16} aria-hidden="true" /> {exporting ? 'Mengekspor…' : 'Ekspor CSV'}
        </button>
      </div>
      <div role="status" aria-live="polite">
        {(exporting || exportNotice) && (
          <p className="rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-3 text-sm text-emerald-800">
            {exporting ? 'Mengekspor… Mengambil seluruh transaksi sesuai akun dan periode.' : exportNotice}
          </p>
        )}
      </div>

      {visibleError && (
        <div role="alert" className="flex gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          <Info className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{visibleError}</span>
        </div>
      )}

      {!filters.accountCode ? (
        <div className="flex min-h-72 flex-col items-center justify-center rounded-2xl border border-dashed border-slate-300 bg-white px-6 text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600">
            <BookOpenCheck className="h-6 w-6" />
          </div>
          <h2 className="mt-4 text-base font-semibold text-slate-900">Pilih akun terlebih dahulu</h2>
          <p className="mt-1 max-w-md text-sm leading-6 text-slate-500">
            Buku besar ditampilkan per akun. Pilih akun dan periode untuk melihat saldo awal, mutasi transaksi, dan saldo akhirnya.
          </p>
        </div>
      ) : (
        <>
          <div className="rounded-2xl border border-slate-200 bg-white px-5 py-4 shadow-sm">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">Akun dipilih</p>
            <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1">
              <span className="text-lg font-semibold text-slate-900">
                {selectedAccount ? `${selectedAccount.code} · ${selectedAccount.name}` : filters.accountCode}
              </span>
              {selectedAccount && (
                <>
                  <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600">
                    Saldo normal: {selectedAccount.normalBalance === 'DEBIT' ? 'Debit' : 'Kredit'}
                  </span>
                  {selectedAccount.status === 'INACTIVE' && (
                    <span className="rounded-full bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-700">
                      Akun nonaktif
                    </span>
                  )}
                </>
              )}
            </div>
          </div>

          {data && <LedgerSummary summary={data.summary} />}
          <LedgerTable
            entries={data?.entries ?? []}
            isLoading={isLoading}
            onOpenJournal={openJournalDetail}
          />
          {data && (
            <LedgerPagination
              pagination={data.pagination}
              onPageChange={(page) => setFilters((current) => ({ ...current, page }))}
            />
          )}
        </>
      )}

      {journalDetail && (
        <JournalDetailDialog
          journal={journalDetail}
          onClose={closeJournalDetail}
          onEdit={() => undefined}
          onPost={() => undefined}
        />
      )}
    </main>
  );
}
