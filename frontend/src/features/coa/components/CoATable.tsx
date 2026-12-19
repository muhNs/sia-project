import { Eye, Pencil, Trash2 } from 'lucide-react';
import { AccountStatusBadge } from './AccountStatusBadge';
import type { Account, AccountGroup, NormalBalance, ReportGroupOption } from '../types/coa.types';

interface CoATableProps {
  accounts: Account[];
  readonly: boolean;
  showBranch: boolean;
  groups: ReportGroupOption[];
  loading: boolean;
  saving: boolean;
  onEdit: (account: Account) => void;
  onDelete: (account: Account) => void;
}

const groupLabel: Record<AccountGroup, string> = {
  ASSET: 'Aset',
  LIABILITY: 'Liabilitas',
  EQUITY: 'Ekuitas',
  REVENUE: 'Pendapatan',
  EXPENSE: 'Beban',
};

const normalBalanceLabel: Record<NormalBalance, string> = {
  DEBIT: 'Debit',
  CREDIT: 'Kredit',
};

export function CoATable({ accounts, readonly, showBranch, groups, loading, saving, onEdit, onDelete }: CoATableProps) {
  if (loading) return <div className="p-10 text-center text-[#64708b]">Memuat Chart of Accounts...</div>;
  if (accounts.length === 0) return <div className="p-10 text-center text-[#64708b]">Belum ada akun yang sesuai dengan filter.</div>;

  return (
    <div className="overflow-auto rounded-lg border border-[#e1e6f5]">
      <table className="w-full border-collapse text-left text-[13px] [&_td_strong]:font-medium min-w-[600px]">
        <thead>
          <tr>
            <th className="bg-[linear-gradient(110deg,#f1f2fa,#edf0f8)] px-[15px] py-3 font-bold whitespace-nowrap">Kode Akun</th>
            <th className="bg-[linear-gradient(110deg,#f1f2fa,#edf0f8)] px-[15px] py-3 font-bold whitespace-nowrap">Nama Akun</th>
            <th className="bg-[linear-gradient(110deg,#f1f2fa,#edf0f8)] px-[15px] py-3 font-bold whitespace-nowrap">Kelompok</th>
            <th className="bg-[linear-gradient(110deg,#f1f2fa,#edf0f8)] px-[15px] py-3 font-bold whitespace-nowrap">Report Group</th>
            {showBranch && <th className="bg-[#edf0f8] px-4 py-3">Cabang</th>}
            <th className="bg-[linear-gradient(110deg,#f1f2fa,#edf0f8)] px-[15px] py-3 font-bold whitespace-nowrap">Saldo Normal</th>
            <th className="bg-[linear-gradient(110deg,#f1f2fa,#edf0f8)] px-[15px] py-3 font-bold whitespace-nowrap">Status</th>
            <th className="bg-[linear-gradient(110deg,#f1f2fa,#edf0f8)] px-[15px] py-3 font-bold whitespace-nowrap text-center">Aksi</th>
          </tr>
        </thead>
        <tbody>
          {accounts.map((account) => (
            <tr key={account.accountId ?? (account.branchId + ':' + account.code)}>
              <td className="border-t border-[#e9edf8] px-[15px] py-2.5 align-top"><strong className="text-[#26344f] tabular-nums">{account.code}</strong></td>
              <td className="border-t border-[#e9edf8] px-[15px] py-2.5 align-top">{account.name}</td>
              <td className="border-t border-[#e9edf8] px-[15px] py-2.5 align-top">{groupLabel[account.group]}</td>
              <td className="border-t border-[#e9edf8] px-[15px] py-2.5 align-top">{account.reportGroup ? groups.find((group) => group.value === account.reportGroup)?.label ?? account.reportGroup : 'Belum dipetakan'}</td>
              {showBranch && <td className="border-t border-[#e9edf8] px-4 py-2.5">{account.branch?.code} · {account.branch?.name}</td>}
              <td className="border-t border-[#e9edf8] px-[15px] py-2.5 align-top">{normalBalanceLabel[account.normalBalance]}</td>
              <td className="border-t border-[#e9edf8] px-[15px] py-2.5 align-top"><AccountStatusBadge status={account.status} /></td>
              <td className="border-t border-[#e9edf8] px-[15px] py-2.5 align-top text-center">
                <div className="inline-flex items-center gap-2">
                  <button
                    type="button"
                    className="cursor-pointer disabled:cursor-not-allowed disabled:opacity-45 focus-visible:outline-[3px] focus-visible:outline-[#a3b0ff] focus-visible:outline-offset-2 inline-flex items-center justify-center border-0 bg-transparent p-0.5 text-[#304cff]"
                    onClick={() => onEdit(account)}
                    disabled={saving}
                    title={`${readonly ? 'Lihat' : 'Edit'} ${account.name}`}
                    aria-label={`${readonly ? 'Lihat' : 'Edit'} akun ${account.name}`}
                  >
                    {readonly ? <Eye size={15} /> : <Pencil size={15} />}
                  </button>
                  {!readonly && <button
                    type="button"
                    className="cursor-pointer disabled:cursor-not-allowed disabled:opacity-45 focus-visible:outline-[3px] focus-visible:outline-[#fca5a5] focus-visible:outline-offset-2 inline-flex items-center justify-center border-0 bg-transparent p-0.5 text-[#dc2626]"
                    onClick={() => onDelete(account)}
                    disabled={saving}
                    title={`Hapus ${account.name}`}
                    aria-label={`Hapus akun ${account.name}`}
                  >
                    <Trash2 size={15} />
                  </button>}
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
