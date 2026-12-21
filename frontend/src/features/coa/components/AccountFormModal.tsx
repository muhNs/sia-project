import { Modal } from '@/components/ui/Modal';
import { useState } from 'react';
import type {
  Account,
  AccountGroup,
  AccountStatus,
  CreateAccountRequest,
  NormalBalance,
  ReportGroupOption,
} from '../types/coa.types';

interface AccountFormModalProps {
  open: boolean;
  reportGroups: ReportGroupOption[];
  account: Account | null;
  saving: boolean;
  error: string;
  onClose: () => void;
  onSubmit: (payload: CreateAccountRequest) => Promise<void>;
}

interface FormState {
  reportGroup: CreateAccountRequest['reportGroup'] | '';
  code: string;
  name: string;
  group: AccountGroup;
  subcategory: string;
  normalBalance: NormalBalance;
  status: AccountStatus;
}

const emptyForm: FormState = {
  reportGroup: '',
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
    reportGroup: account.reportGroup ?? '',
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
  reportGroups,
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

    if (saving) return;
    if (!form.reportGroup) { setLocalError('Report Group wajib dipilih.'); return; }
    if (!code || !name) {
      setLocalError('Kode akun dan nama akun wajib diisi.');
      return;
    }

    await onSubmit({
      ...form,
      reportGroup: form.reportGroup,
      code,
      name,
      subcategory: form.subcategory.trim() || null,
    });
  }

  return (
    <Modal open={open} title={account ? 'Edit Akun' : 'Tambah Akun'} dismissible={!saving} onClose={onClose} maxWidthClass="sm:max-w-xl">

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
              <select className="h-10 w-full min-w-0 rounded-lg border border-[#d5dce8] bg-white px-2.5 py-0 text-xs font-normal text-[#172033] outline-none focus:border-[#7891f4] focus:shadow-[0_0_0_3px_rgba(52,89,230,.09)]" value={form.group} onChange={(event) => patch({ group: event.target.value as AccountGroup, reportGroup: '' })}>
                <option value="ASSET">Aset</option>
                <option value="LIABILITY">Liabilitas</option>
                <option value="EQUITY">Ekuitas</option>
                <option value="REVENUE">Pendapatan</option>
                <option value="EXPENSE">Beban</option>
              </select>
            </label>

            <label className="flex min-w-0 flex-col gap-[5px] text-xs font-semibold">
              <span>Report Group *</span>
              <select required value={form.reportGroup} onChange={(event) => patch({
                reportGroup: reportGroups.find((item) => item.value === event.target.value)?.value ?? '',
              })}
                className="h-10 min-w-0 rounded-lg border border-slate-300 px-2.5 text-sm font-normal">
                <option value="">Pilih Report Group</option>
                {reportGroups.filter((item) => item.kategori_akun === form.group).map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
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
    </Modal>
  );
}
