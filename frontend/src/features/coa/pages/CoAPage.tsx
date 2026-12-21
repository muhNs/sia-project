import { isAxiosError } from 'axios';
import { useSearchParams } from 'react-router-dom';
import { Modal } from '@/components/ui/Modal';
import { useBranchScope } from '@/features/branches/hooks/useBranchScope';
import { useApiRead } from '@/shared/api/useApiRead';
import { getAccount, getReportGroups } from '../api/coa.api';
import { Plus, Upload } from "lucide-react";
import { useCallback, useState } from "react";
import { useAuth } from "@/features/auth/authContext";
import { AccountFormModal } from "../components/AccountFormModal";
import { AccountImportModal } from "../components/AccountImportModal";
import { CoAFilters } from "../components/CoAFilters";
import { CoAPagination } from "../components/CoAPagination";
import { CoATable } from "../components/CoATable";
import { useAccountMutation } from "../hooks/useAccountMutation";
import { useAccounts } from "../hooks/useAccounts";
import type {
  Account,
  AccountImportResult,
  AccountListQuery,
  CreateAccountRequest,
  ReportGroupOption,
} from "../types/coa.types";

const initialQuery: AccountListQuery = {
  search: "",
  group: "",
  status: "",
  page: 1,
  pageSize: 10,
};

export function CoAPage() {
  const { user } = useAuth();
  const canCreate = user?.role === 'ACCOUNTANT';
  const { branchId } = useBranchScope();
  const [searchParams] = useSearchParams();
  const [query, setQuery] = useState<AccountListQuery>(() => ({ ...initialQuery, branchId, reportGroup: searchParams.get('report_group') ?? '' }));
  const registry = useApiRead(getReportGroups);
  const groups = registry.data ?? [];
  const [confirmGroupChange, setConfirmGroupChange] = useState<CreateAccountRequest>();
  const [modalOpen, setModalOpen] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const [selectedAccount, setSelectedAccount] = useState<Account | null>(null);
  const [successMessage, setSuccessMessage] = useState("");

  const changePage = useCallback((page: number) => {
    setQuery((current) => ({ ...current, page }));
  }, []);
  const { items, total, loading, error, refetch } = useAccounts(query, changePage);
  const mutation = useAccountMutation();

  function handleImportSuccess(result: AccountImportResult) {
    setImportOpen(false);
    setSuccessMessage(`Impor selesai: ${result.created} akun ditambahkan, ${result.skipped} akun dilewati.`);
    refetch();
  }

  function openCreate() {
    setSelectedAccount(null);
    mutation.clearError();
    setSuccessMessage("");
    setModalOpen(true);
  }

  function openEdit(account: Account) {
    setSelectedAccount(account);
    mutation.clearError();
    setSuccessMessage("");
    setModalOpen(true);
  }

  function closeModal() {
    if (mutation.saving) return;
    mutation.clearError();
    setModalOpen(false);
  }

  async function handleDelete(account: Account) {
    const confirmed = window.confirm(
      `Hapus akun ${account.code} - ${account.name}? Tindakan ini tidak dapat dibatalkan.`,
    );
    if (!confirmed) return;

    mutation.clearError();
    setSuccessMessage("");

    try {
      await mutation.remove(account.code);
      setSuccessMessage("Akun berhasil dihapus.");
      refetch();
    } catch {
      // Error ditampilkan melalui hook di halaman.
    }
  }

  async function saveAccount(payload: CreateAccountRequest, confirm = false) {
    try {
      if (selectedAccount) {
        await mutation.update(selectedAccount.code, { ...payload, confirmReportGroupChange: confirm || undefined });
        setSuccessMessage("Akun berhasil diperbarui.");
      } else {
        await mutation.create(payload);
        setSuccessMessage("Akun berhasil ditambahkan.");
      }
      setModalOpen(false);
      refetch();
      setConfirmGroupChange(undefined);
    } catch (error) {
      if (!confirm && isAxiosError(error) && error.response?.status === 409 && /confirmReportGroupChange/.test(error.message)) {
        mutation.clearError();
        setConfirmGroupChange(payload);
      }
    }
  }

  return (
    <section className="w-full rounded-xl border border-[#e6eaf2] bg-white p-4 sm:p-5">
      <div className="mb-4 flex items-center justify-between gap-4 border-b border-[#e9ecf8] pb-5 max-[700px]:flex-wrap">
        {canCreate && (
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => {
                mutation.clearError();
                setSuccessMessage('');
                setImportOpen(true);
              }}
              disabled={mutation.saving}
              className="inline-flex items-center justify-center gap-2 rounded-lg border border-[#cfd5ee] bg-white px-3.5 py-2.5 text-xs font-semibold text-[#304cff] hover:bg-blue-50 focus-visible:outline-[3px] focus-visible:outline-[#a3b0ff] disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Upload size={16} aria-hidden="true" /> Impor Akun
            </button>
            <button
              className="cursor-pointer disabled:cursor-not-allowed disabled:opacity-45 focus-visible:outline-[3px] focus-visible:outline-[#a3b0ff] focus-visible:outline-offset-2 inline-flex items-center justify-center gap-[7px] rounded-md px-[13px] py-2 text-xs font-semibold whitespace-nowrap border border-[#4058ed] bg-[linear-gradient(#536cff,#3652ee)] text-white shadow-[0_2px_3px_#354ff125]"
              type="button"
              onClick={openCreate}
            >
              <Plus size={17} /> Tambah Akun
            </button>
          </div>
        )}
      </div>

      {successMessage && (
        <div role="status" aria-live="polite" className="mb-3 bg-[#e0f7e7] p-3 text-[#17663c]">
          {successMessage}
        </div>
      )}

      {!modalOpen && mutation.error && (
        <div className="mb-3 bg-[#fff0f0] p-3 text-[#b92323]">
          {mutation.error}
        </div>
      )}

      {registry.error && <p role="alert" className="mb-3 text-sm text-rose-700">{registry.error} <button className="underline" onClick={registry.reload}>Muat ulang Report Group</button></p>}
      <CoAFilters value={query} groups={groups} onChange={setQuery} />

      <div>
        {error && (
          <div className="m-3 bg-[#fff0f0] p-3 text-[#b92323]">{error} <button className="underline" onClick={refetch}>Coba lagi</button></div>
        )}
        <CoATable
          accounts={error ? [] : items}
          groups={groups}
          readonly={!canCreate}
          showBranch={!canCreate && !branchId}
          loading={loading}
          saving={mutation.saving}
          onEdit={openEdit}
          onDelete={handleDelete}
        />
        <CoAPagination
          page={query.page}
          pageSize={query.pageSize}
          total={total}
          onPageChange={changePage}
        />
      </div>

      {modalOpen && !canCreate && selectedAccount && <AccountDetails account={selectedAccount} groups={groups} onClose={closeModal} />}
      {modalOpen && canCreate && (
        <AccountFormModal
          open
          reportGroups={groups}
          account={selectedAccount}
          saving={mutation.saving}
          error={mutation.error}
          onClose={closeModal}
          onSubmit={saveAccount}
        />
      )}
      {confirmGroupChange && <Modal open title="Ubah Report Group?" maxWidthClass="sm:max-w-md" dismissible={!mutation.saving}
        onClose={() => setConfirmGroupChange(undefined)}>
        <p className="text-sm">Pengelompokan dan subtotal pada laporan historis dapat berubah.</p>
        {mutation.error && <p role="alert" className="mt-2 text-sm text-rose-700">{mutation.error}</p>}
        <div className="mt-4 flex justify-end gap-3 text-sm"><button disabled={mutation.saving} onClick={() => setConfirmGroupChange(undefined)}>Batal</button>
          <button disabled={mutation.saving} className="rounded-lg bg-indigo-600 px-4 py-2 text-white disabled:opacity-50"
            onClick={() => void saveAccount(confirmGroupChange, true)}>Konfirmasi perubahan</button></div>
      </Modal>}
      {importOpen && canCreate && (
        <AccountImportModal onClose={() => setImportOpen(false)} onSuccess={handleImportSuccess} />
      )}
    </section>
  );
}

function AccountDetails({ account, groups, onClose }: { account: Account; groups: ReportGroupOption[]; onClose: () => void }) {
  const load = useCallback((signal: AbortSignal) => getAccount(account.code, account.branchId, signal), [account.code, account.branchId]);
  const { data, error, loading, reload } = useApiRead(load);
  return <Modal open title={account.code + ' · ' + account.name} onClose={onClose} maxWidthClass="sm:max-w-lg">
    {loading && <p role="status" className="text-sm">Memuat detail akun…</p>}
    {error && <p role="alert" className="text-sm text-rose-700">{error} <button className="underline" onClick={reload}>Coba lagi</button></p>}
    {data && <dl className="grid grid-cols-2 gap-3 text-sm">
      <div><dt className="text-slate-500">Cabang</dt><dd>{data.branch?.name}</dd></div>
      <div><dt className="text-slate-500">Report Group</dt><dd>{groups.find((group) => group.value === data.reportGroup)?.label ?? data.reportGroup ?? 'Belum dipetakan'}</dd></div>
      <div><dt className="text-slate-500">Subkategori</dt><dd>{data.subcategory || '—'}</dd></div>
      <div><dt className="text-slate-500">Status</dt><dd>{data.status === 'ACTIVE' ? 'Aktif' : 'Nonaktif'}</dd></div>
    </dl>}
  </Modal>;
}
