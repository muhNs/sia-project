import { CheckCircle2, FileDown, Plus, RefreshCw, X } from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/features/auth/authContext';
import { downloadCsv } from '@/shared/csv';
import { useBranchScope } from '@/features/branches/hooks/useBranchScope';
import { useApiRead } from '@/shared/api/useApiRead';
import { Modal } from '@/components/ui/Modal';
import {
  deleteJournal,
  exportJournalCsv,
  getJournal,
  postJournal,
  updateJournal,
} from '../api/journal.api';
import { JournalActionDialog } from '../components/JournalActionDialog';
import { JournalDetailDialog } from '../components/JournalDetailDialog';
import { JournalEditDialog } from '../components/JournalEditDialog';
import { JournalFilters } from '../components/JournalFilters';
import { JournalTable } from '../components/JournalTable';
import { Pagination } from '../components/Pagination';
import { useJournalAccountOptions } from '../hooks/useJournalAccountOptions';
import { useJournals } from '../hooks/useJournals';
import type { Journal, JournalDraftPayload, JournalListQuery } from '../types/journal.types';
import type { User } from '@/features/users/types/user.types';

const initialQuery: JournalListQuery = {
  search: '',
  dateFrom: '',
  dateTo: '',
  status: '',
  source: '',
  accountCode: '',
  page: 1,
  pageSize: 10,
};

type JournalDialog = { kind: 'detail' | 'edit' | 'post' | 'delete'; id: number } | null;
type JournalMutation = '' | 'edit' | 'post' | 'delete';

function errorMessage(error: unknown, fallback: string) {
  return error instanceof Error && error.message ? error.message : fallback;
}

function canManageJournal(user: User | null, journal: Journal) {
  return user?.role === 'ACCOUNTANT' && journal.status === 'DRAFT' && journal.type === 'GENERAL' && journal.createdBy === user.id;
}

function manageDeniedReason(user: User | null, journal: Journal) {
  if (journal.type === 'OPENING') {
    return 'Saldo awal dikelola oleh Accountant melalui halaman Saldo Awal.';
  }
  if (!user || user.role === 'ADMIN') return 'Akses baca';
  return 'Draft milik akuntan lain.';
}

export function JournalListPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { user } = useAuth();
  const { branchId } = useBranchScope();
  const [searchParams, setSearchParams] = useSearchParams();
  const linkedId = Number(searchParams.get('journalId'));
  const accountFilterEnabled = user?.role === 'ACCOUNTANT' || !!branchId;
  const [query, setQuery] = useState<JournalListQuery>(() => ({ ...initialQuery, branchId }));
  const journals = useJournals(query);
  const accountOptions = useJournalAccountOptions(branchId, accountFilterEnabled, true);
  const exportRequest = useRef<AbortController>(null);
  useEffect(() => () => exportRequest.current?.abort(), []);
  const [dialog, setDialog] = useState<JournalDialog>(null);
  const [notice, setNotice] = useState(() =>
    typeof location.state?.journalNotice === 'string' ? location.state.journalNotice : '',
  );
  const [mutation, setMutation] = useState<JournalMutation>('');
  const [actionError, setActionError] = useState('');
  const [exporting, setExporting] = useState(false);
  const invalidPeriod = Boolean(query.dateFrom && query.dateTo && query.dateFrom > query.dateTo);
  const selected = dialog ? journals.items.find(journal => journal.id === dialog.id) : undefined;

  async function exportCsv() {
    if (!journals.total || invalidPeriod || exporting) return;
    setExporting(true);
    setActionError('');
    try {
      const controller = new AbortController();
      exportRequest.current = controller;
      const csv = await exportJournalCsv(query, controller.signal);
      if (controller.signal.aborted) return;
      const period = query.dateFrom || query.dateTo
        ? `${query.dateFrom || 'awal'}_${query.dateTo || 'akhir'}`
        : 'semua-periode';
      downloadCsv(csv, `jurnal-umum_${period}.csv`);
      setNotice('Ekspor jurnal selesai sesuai filter yang dipilih.');
    } catch (error) {
      setActionError(errorMessage(error, 'Gagal mengekspor jurnal.'));
    } finally {
      setExporting(false);
    }
  }

  async function confirmAction() {
    if (!selected || selected.status !== 'DRAFT' || !dialog || mutation) return;
    if (dialog.kind !== 'post' && dialog.kind !== 'delete') return;
    if (!canManageJournal(user, selected)) {
      setActionError(manageDeniedReason(user, selected));
      return;
    }
    const action = dialog.kind;
    setMutation(action);
    setActionError('');
    try {
      if (action === 'post') {
        await postJournal(selected.id);
        setNotice(`Jurnal ${selected.transactionCode} berhasil diposting.`);
      } else {
        await deleteJournal(selected.id);
        setNotice(`Draft ${selected.transactionCode} berhasil dihapus.`);
      }
      setDialog(null);
      if (action === 'delete' && journals.items.length === 1 && query.page > 1) {
        setQuery(current => ({ ...current, page: current.page - 1 }));
      } else {
        await journals.refetch();
      }
    } catch (error) {
      setActionError(errorMessage(error, `Gagal ${action === 'post' ? 'memposting' : 'menghapus'} jurnal.`));
    } finally {
      setMutation('');
    }
  }

  async function saveEdit(input: JournalDraftPayload) {
    if (!selected || mutation) return;
    if (!canManageJournal(user, selected)) {
      setActionError(manageDeniedReason(user, selected));
      return;
    }
    setMutation('edit');
    setActionError('');
    try {
      const updated = await updateJournal(selected.id, input);
      setDialog(null);
      setNotice(`Draft ${updated.transactionCode} berhasil diperbarui.`);
      await journals.refetch();
    } catch (error) {
      setActionError(errorMessage(error, 'Gagal memperbarui jurnal.'));
    } finally {
      setMutation('');
    }
  }

  function openDialog(nextDialog: NonNullable<JournalDialog>) {
    setActionError('');
    const journal = journals.items.find(item => item.id === nextDialog.id);
    if (
      nextDialog.kind !== 'detail'
      && journal
      && !canManageJournal(user, journal)
    ) {
      setActionError(manageDeniedReason(user, journal));
      return;
    }
    setDialog(nextDialog);
  }

  function editJournal(journal: Journal) {
    if (journal.type === 'OPENING') {
      navigate('/saldo-awal');
      return;
    }
    openDialog({ kind: 'edit', id: journal.id });
  }

  return (
    <section
      className="w-full rounded-xl border border-[#e6eaf2] bg-white p-4 sm:p-5"
      aria-busy={journals.loading || mutation !== '' || exporting}
    >
      <div className="mb-5 flex flex-wrap items-center justify-end gap-4 border-b border-[#e9ecf8] pb-5">
        <div className="flex w-full gap-2 sm:w-auto">
          <button
            type="button"
            onClick={() => void exportCsv()}
            disabled={!journals.total || invalidPeriod || exporting}
            className="inline-flex flex-1 items-center justify-center gap-2 rounded-lg border border-[#cfd5ee] bg-white px-3.5 py-2.5 text-xs font-semibold text-[#304cff] hover:bg-blue-50 disabled:cursor-not-allowed disabled:opacity-40 sm:flex-none"
          >
            <FileDown size={16} /> {exporting ? 'Mengekspor…' : 'Export CSV'}
          </button>
          {user?.role === 'ACCOUNTANT' && <button
            type="button"
            onClick={() => navigate('/journals/create')}
            className="inline-flex flex-1 items-center justify-center gap-2 rounded-lg border border-[#4058ed] bg-[linear-gradient(#536cff,#3652ee)] px-3.5 py-2.5 text-xs font-semibold text-white shadow-sm hover:brightness-95 sm:flex-none"
          >
            <Plus size={16} /> Tambah Jurnal
          </button>}
        </div>
      </div>

      <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-lg bg-[#f8f9fd] px-3.5 py-3">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-[11px] text-[#64708b]">
          <span><strong className="text-[#172033]">{journals.total}</strong> jurnal sesuai</span>
          <span className="inline-flex items-center gap-1.5"><span className="size-1.5 rounded-full bg-amber-500" /><strong className="text-[#a75b00]">{journals.draftCount}</strong> Draft</span>
          <span className="inline-flex items-center gap-1.5"><span className="size-1.5 rounded-full bg-emerald-500" /><strong className="text-[#16703d]">{journals.postedCount}</strong> Posted</span>
        </div>
        <span className="rounded-md border border-[#dce2f4] bg-white px-2 py-1 text-[10px] font-medium text-[#64708b]">Data API jurnal</span>
      </div>

      {notice && (
        <div role="status" aria-live="polite" className="mb-4 flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-3 text-xs text-emerald-800">
          <CheckCircle2 size={16} className="shrink-0" /><span className="flex-1">{notice}</span>
          <button type="button" aria-label="Tutup pemberitahuan" onClick={() => setNotice('')} className="grid size-7 place-items-center rounded-md hover:bg-emerald-100"><X size={15} /></button>
        </div>
      )}

      {(journals.error || accountOptions.error || actionError) && (
        <div role="alert" className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-red-200 bg-red-50 px-3.5 py-3 text-xs text-red-700">
          <span>{actionError || journals.error || accountOptions.error}</span>
          {journals.error && (
            <button type="button" onClick={() => void journals.refetch()} className="inline-flex items-center gap-1.5 rounded-md border border-red-200 bg-white px-2.5 py-1.5 font-semibold hover:bg-red-100"><RefreshCw size={13} /> Coba lagi</button>
          )}
        </div>
      )}

      {user?.role === 'ACCOUNTANT' && location.state?.cashMappingMissing === true && <p className="mb-3 text-sm text-amber-800">Klasifikasi nomor jurnal belum memakai mapping kas/bank. <Link to="/branches" className="underline">Buka Cabang Saya</Link></p>}
      <JournalFilters value={query} accounts={accountOptions.accounts} accountFilterEnabled={accountFilterEnabled} onChange={setQuery} />
      {invalidPeriod && <p role="alert" className="mb-4 rounded-lg bg-red-50 px-3 py-2.5 text-xs text-red-700">Tanggal mulai tidak boleh melebihi tanggal akhir. Sesuaikan periode untuk menampilkan jurnal.</p>}
      {journals.loading && <p role="status" className="mb-3 rounded-lg bg-blue-50 px-3 py-2.5 text-xs text-blue-700">Memuat jurnal dari backend…</p>}

      <JournalTable
        journals={journals.items}
        showBranch={user?.role === 'ADMIN' && !branchId}
        onView={journal => openDialog({ kind: 'detail', id: journal.id })}
        onEdit={editJournal}
        onPost={journal => openDialog({ kind: 'post', id: journal.id })}
        onDelete={journal => openDialog({ kind: 'delete', id: journal.id })}
        canManage={journal => canManageJournal(user, journal)}
        manageDeniedReason={journal => manageDeniedReason(user, journal)}
      />
      <Pagination
        page={journals.page}
        pageSize={journals.pageSize}
        total={journals.total}
        onPageChange={nextPage => setQuery(current => ({ ...current, page: nextPage }))}
      />

      <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-[#edf0f8] pt-4">
        <p className="max-w-lg text-[10px] leading-5 text-[#78829c]">Daftar, filter, mutasi, dan ekspor membaca data langsung dari API jurnal.</p>
        <button type="button" disabled={journals.loading} onClick={() => void journals.refetch()} className="inline-flex items-center gap-1.5 text-[11px] font-medium text-[#64708b] hover:text-[#304cff] disabled:opacity-50"><RefreshCw size={13} /> Muat ulang</button>
      </div>

      {!dialog && Number.isSafeInteger(linkedId) && linkedId > 0 && <LinkedJournal id={linkedId} branchId={branchId} onClose={() => setSearchParams(current => {
        const params = new URLSearchParams(current);
        params.delete('journalId');
        return params;
      }, { replace: true })} />}
      {selected && dialog?.kind === 'detail' && (
        <JournalDetailDialog
          journal={selected}
          onClose={() => setDialog(null)}
          onEdit={() => editJournal(selected)}
          onPost={() => openDialog({ kind: 'post', id: selected.id })}
          canManage={canManageJournal(user, selected)}
          manageDeniedReason={manageDeniedReason(user, selected)}
        />
      )}
      {selected && dialog?.kind === 'edit' && (
        <JournalEditDialog
          key={selected.id}
          journal={selected}
          accounts={accountOptions.accounts}
          existingCodes={journals.items.filter(journal => journal.id !== selected.id).map(journal => journal.transactionCode)}
          onClose={() => setDialog(null)}
          onSave={input => void saveEdit(input)}
          saving={mutation === 'edit'}
          error={actionError}
        />
      )}
      {selected && (dialog?.kind === 'post' || dialog?.kind === 'delete') && (
        <JournalActionDialog
          action={dialog.kind}
          journal={selected}
          onClose={() => setDialog(null)}
          onConfirm={() => void confirmAction()}
          busy={mutation === dialog.kind}
          error={actionError}
        />
      )}
    </section>
  );
}

function LinkedJournal({ id, branchId, onClose }: { id: number; branchId?: number; onClose: () => void }) {
  const load = useCallback((signal: AbortSignal) => getJournal(id, signal, branchId), [id, branchId]);
  const { data, error, loading, reload } = useApiRead(load);
  if (data) return <JournalDetailDialog journal={data} onClose={onClose} canManage={false} manageDeniedReason="Detail jurnal tersimpan." onEdit={onClose} onPost={onClose} />;
  return <Modal open title="Detail Jurnal" onClose={onClose} maxWidthClass="sm:max-w-lg">
    {loading && <p role="status">Memuat jurnal…</p>}
    {error && <p role="alert" className="text-rose-700">{error} <button onClick={reload} className="underline">Coba lagi</button></p>}
  </Modal>;
}
