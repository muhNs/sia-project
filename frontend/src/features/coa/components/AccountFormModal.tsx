import { X } from 'lucide-react';
import { useState } from 'react';
import type {
  Account,
  AccountGroup,
  AccountStatus,
  CreateAccountRequest,
  NormalBalance,
} from '../types/coa.types';

interface AccountFormModalProps {
  open: boolean;
  account: Account | null;
  saving: boolean;
  error: string;
  onClose: () => void;
  onSubmit: (payload: CreateAccountRequest) => Promise<void>;
}

interface FormState {
  code: string;
  name: string;
  group: AccountGroup;
  subcategory: string;
  normalBalance: NormalBalance;
  status: AccountStatus;
}

const emptyForm: FormState = {
  code: '',
  name: '',
  group: 'ASSET',
  subcategory: '',
  normalBalance: 'DEBIT',
  status: 'ACTIVE',
};

function initialForm(account: Account | null): FormState {
  if (!account) return emptyForm;

  return {
    code: account.code,
    name: account.name,
    group: account.group,
    subcategory: account.subcategory ?? '',
    normalBalance: account.normalBalance,
    status: account.status,
  };
}

export function AccountFormModal({
  open,
  account,
  saving,
  error,
  onClose,
  onSubmit,
}: AccountFormModalProps) {
  const [form, setForm] = useState<FormState>(() => initialForm(account));
  const [localError, setLocalError] = useState('');

  if (!open) return null;

  function patch(next: Partial<FormState>) {
    setForm((current) => ({ ...current, ...next }));
    setLocalError('');
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const code = form.code.trim();
    const name = form.name.trim();

    if (!code || !name) {
      setLocalError('Kode akun dan nama akun wajib diisi.');
      return;
    }

    await onSubmit({
      ...form,
      code,
      name,
      subcategory: form.subcategory.trim() || null,
    });
  }

  return (
    <div className="fixed inset-0 z-80 grid place-items-center bg-[rgba(15,23,42,0.46)] p-5 backdrop-blur-[2px]" role="presentation" onMouseDown={onClose}>
      <div className="max-h-[calc(100vh-40px)] w-full max-w-[620px] overflow-y-auto rounded-[15px] border border-[#dde3ee] bg-white p-[18px] shadow-[0_22px_60px_rgba(15,23,42,0.20)]" role="dialog" aria-modal="true" aria-labelledby="account-form-title" onMouseDown={(event) => event.stopPropagation()}>
        <div className="mb-4 flex items-start justify-between gap-4 [&_h2]:m-0 [&_h2]:text-[19px] [&_h2]:text-[#172033] [&_p]:mt-1 [&_p]:text-[11px] [&_p]:text-[#6b7280]">
          <div>
            <h2 id="account-form-title">{account ? 'Edit Akun' : 'Tambah Akun'}</h2>
            <p>{account ? 'Perbarui informasi master akun.' : 'Tambahkan akun baru ke Chart of Accounts.'}</p>
          </div>
          <button type="button" className="cursor-pointer disabled:cursor-not-allowed disabled:opacity-45 focus-visible:outline-[3px] focus-visible:outline-[#a3b0ff] focus-visible:outline-offset-2 grid size-[34px] place-items-center rounded-[9px] border border-[#dde3ee] bg-white text-[#59647b]" onClick={onClose} aria-label="Tutup form">
            <X size={18} />
          </button>
        </div>

        <form onSubmit={handleSubmit}>
          {(localError || error) && <div className="mb-3 bg-[#fff0f0] p-3 text-[#b92323]">{localError || error}</div>}

          <div className="grid grid-cols-2 gap-3 max-[560px]:grid-cols-1">
            <label className="flex min-w-0 flex-col gap-[5px] text-[11px] font-semibold">
              <span>Kode Akun <em className="text-[#ef3030] not-italic">*</em></span>
              <input className="h-10 w-full min-w-0 rounded-lg border border-[#d5dce8] bg-white px-2.5 py-0 text-xs font-normal text-[#172033] outline-none focus:border-[#7891f4] focus:shadow-[0_0_0_3px_rgba(52,89,230,.09)]" value={form.code} onChange={(event) => patch({ code: event.target.value })} placeholder="Contoh: 1101" maxLength={20} autoFocus />
            </label>

            <label className="flex min-w-0 flex-col gap-[5px] text-[11px] font-semibold">
              <span>Nama Akun <em className="text-[#ef3030] not-italic">*</em></span>
              <input className="h-10 w-full min-w-0 rounded-lg border border-[#d5dce8] bg-white px-2.5 py-0 text-xs font-normal text-[#172033] outline-none focus:border-[#7891f4] focus:shadow-[0_0_0_3px_rgba(52,89,230,.09)]" value={form.name} onChange={(event) => patch({ name: event.target.value })} placeholder="Contoh: Kas" maxLength={100} />
            </label>

            <label className="flex min-w-0 flex-col gap-[5px] text-[11px] font-semibold">
              <span>Kelompok Akun</span>
              <select className="h-10 w-full min-w-0 rounded-lg border border-[#d5dce8] bg-white px-2.5 py-0 text-xs font-normal text-[#172033] outline-none focus:border-[#7891f4] focus:shadow-[0_0_0_3px_rgba(52,89,230,.09)]" value={form.group} onChange={(event) => patch({ group: event.target.value as AccountGroup })}>
                <option value="ASSET">Aset</option>
                <option value="LIABILITY">Liabilitas</option>
                <option value="EQUITY">Ekuitas</option>
                <option value="REVENUE">Pendapatan</option>
                <option value="EXPENSE">Beban</option>
              </select>
            </label>

            <label className="flex min-w-0 flex-col gap-[5px] text-[11px] font-semibold">
              <span>Subkategori Akun</span>
              <input className="h-10 w-full min-w-0 rounded-lg border border-[#d5dce8] bg-white px-2.5 py-0 text-xs font-normal text-[#172033] outline-none focus:border-[#7891f4] focus:shadow-[0_0_0_3px_rgba(52,89,230,.09)]" value={form.subcategory} onChange={(event) => patch({ subcategory: event.target.value })} placeholder="Contoh: Aset Lancar" maxLength={100} />
            </label>

            <label className="flex min-w-0 flex-col gap-[5px] text-[11px] font-semibold">
              <span>Saldo Normal</span>
              <select className="h-10 w-full min-w-0 rounded-lg border border-[#d5dce8] bg-white px-2.5 py-0 text-xs font-normal text-[#172033] outline-none focus:border-[#7891f4] focus:shadow-[0_0_0_3px_rgba(52,89,230,.09)]" value={form.normalBalance} onChange={(event) => patch({ normalBalance: event.target.value as NormalBalance })}>
                <option value="DEBIT">Debit</option>
                <option value="CREDIT">Kredit</option>
              </select>
            </label>

            <label className="flex min-w-0 flex-col gap-[5px] text-[11px] font-semibold">
              <span>Status</span>
              <select className="h-10 w-full min-w-0 rounded-lg border border-[#d5dce8] bg-white px-2.5 py-0 text-xs font-normal text-[#172033] outline-none focus:border-[#7891f4] focus:shadow-[0_0_0_3px_rgba(52,89,230,.09)]" value={form.status} onChange={(event) => patch({ status: event.target.value as AccountStatus })}>
                <option value="ACTIVE">Aktif</option>
                <option value="INACTIVE">Tidak Aktif</option>
              </select>
            </label>
          </div>

          <p className="mt-[14px] rounded-lg bg-[#f5f7fb] px-[11px] py-2.5 text-[10px] leading-normal text-[#59647a]">
            CoA hanya menyimpan struktur akun. Nominal saldo tidak dikelola dari halaman ini.
          </p>

          <div className="mt-[18px] flex justify-end gap-[9px] border-t border-[#edf0f5] pt-[14px] max-[560px]:[&_button]:flex-1">
            <button type="button" className="cursor-pointer disabled:cursor-not-allowed disabled:opacity-45 focus-visible:outline-[3px] focus-visible:outline-[#a3b0ff] focus-visible:outline-offset-2 inline-flex items-center justify-center gap-[7px] rounded-md px-[13px] py-2 text-xs font-semibold whitespace-nowrap border border-[#6578ff] bg-white text-[#2446ff]" onClick={onClose} disabled={saving}>Batal</button>
            <button type="submit" className="cursor-pointer disabled:cursor-not-allowed disabled:opacity-45 focus-visible:outline-[3px] focus-visible:outline-[#a3b0ff] focus-visible:outline-offset-2 inline-flex items-center justify-center gap-[7px] rounded-md px-[13px] py-2 text-xs font-semibold whitespace-nowrap border border-[#4058ed] bg-[linear-gradient(#536cff,#3652ee)] text-white shadow-[0_2px_3px_#354ff125]" disabled={saving}>{saving ? 'Menyimpan...' : account ? 'Simpan Perubahan' : 'Tambah Akun'}</button>
          </div>
        </form>
      </div>
    </div>
  );
}
