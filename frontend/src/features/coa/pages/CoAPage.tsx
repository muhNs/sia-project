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
  const canCreate = user?.role === 'ADMIN' || user?.role === 'ACCOUNTANT';
  const [query, setQuery] = useState<AccountListQuery>(initialQuery);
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

  async function handleSubmit(payload: CreateAccountRequest) {
    try {
      if (selectedAccount) {
        await mutation.update(selectedAccount.code, payload);
        setSuccessMessage("Akun berhasil diperbarui.");
      } else {
        await mutation.create(payload);
        setSuccessMessage("Akun berhasil ditambahkan.");
      }
      setModalOpen(false);
      refetch();
    } catch {
      // Error ditampilkan melalui hook pada modal.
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

      <CoAFilters value={query} onChange={setQuery} />

      <div>
        {error && (
          <div className="m-3 bg-[#fff0f0] p-3 text-[#b92323]">{error}</div>
        )}
        <CoATable
          accounts={items}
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

      {modalOpen && (
        <AccountFormModal
          open
          account={selectedAccount}
          saving={mutation.saving}
          error={mutation.error}
          onClose={closeModal}
          onSubmit={handleSubmit}
        />
      )}
      {importOpen && canCreate && (
        <AccountImportModal onClose={() => setImportOpen(false)} onSuccess={handleImportSuccess} />
      )}
    </section>
  );
}
