import type { JournalStatus } from '../types/journal.types';

export function JournalStatusBadge({ status }: { status: JournalStatus }) {
  return <span className={`rounded-[20px] px-[9px] py-[3px] text-[10px] font-semibold whitespace-nowrap ${status === 'DRAFT' ? 'bg-[#fff0c9] text-[#a75b00]' : 'bg-[#c9f2d5] text-[#16703d]'}`}>{status}</span>;
}
