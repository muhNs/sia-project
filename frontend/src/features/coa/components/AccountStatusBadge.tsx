import type { AccountStatus } from '../types/coa.types';

interface AccountStatusBadgeProps {
  status: AccountStatus;
}

export function AccountStatusBadge({ status }: AccountStatusBadgeProps) {
  return (
    <span className={`inline-flex h-[23px] items-center rounded-[20px] px-[9px] py-[3px] text-[10px] font-semibold whitespace-nowrap ${status === 'ACTIVE' ? "bg-[#dff5e8] text-[#16683d]" : "bg-[#edf0f5] text-[#667085]"}`}>
      {status === 'ACTIVE' ? 'Aktif' : 'Tidak Aktif'}
    </span>
  );
}
