import { formatLedgerCurrency } from '@/features/ledger/ledger.format';
import { Eye, LockKeyhole, Pencil, Send, Trash2 } from 'lucide-react';
import type { Journal } from '../types/journal.types';
import { formatJournalDate, getJournalTotals, journalNumber } from '../journal.helpers';
import { JournalStatusBadge } from './JournalStatusBadge';

interface JournalTableProps {
  journals: Journal[];
  showBranch?: boolean;
  onView: (journal: Journal) => void;
  onEdit: (journal: Journal) => void;
  onPost: (journal: Journal) => void;
  onDelete: (journal: Journal) => void;
  canManage: (journal: Journal) => boolean;
  manageDeniedReason: (journal: Journal) => string;
}

export function JournalTable({
  journals,
  showBranch,
  onView,
  onEdit,
  onPost,
  onDelete,
  canManage,
  manageDeniedReason,
}: JournalTableProps) {
  if (!journals.length) {
    return (
      <div className="grid min-h-52 place-items-center rounded-lg border border-dashed border-[#dce2f4] px-5 text-center">
        <div><p className="text-sm font-semibold text-[#303963]">Tidak ada jurnal yang sesuai.</p><p className="mt-2 text-xs text-[#78829c]">Coba ubah pencarian atau filter periode, status, akun, dan sumber.</p></div>
      </div>
    );
  }
  const totalDebit = journals.reduce((sum, journal) => sum + getJournalTotals(journal).debit, 0n);
  const totalCredit = journals.reduce((sum, journal) => sum + getJournalTotals(journal).credit, 0n);
  const actionStyle = 'inline-flex min-h-8 items-center justify-center gap-1.5 rounded-md border px-2 py-1.5 text-[10px] font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-500';

  return (
    <div
      className="overflow-x-auto rounded-lg border border-[#e1e6f5] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-500"
      role="region"
      aria-label="Daftar jurnal umum"
      tabIndex={0}
    >
      <table className="w-full min-w-[1080px] border-collapse text-left text-[13px] text-[#303963]">
        <caption className="sr-only">Daftar jurnal umum dan rincian debit kredit per transaksi</caption>
        <thead className="bg-[linear-gradient(110deg,#f1f2fa,#edf0f8)] text-[#172033]">
          <tr>
            <th scope="col" className="whitespace-nowrap px-3 py-3.5">Tanggal</th>
            <th scope="col" className="whitespace-nowrap px-3 py-3.5">Kode Transaksi</th>
            {showBranch && <th scope="col" className="px-3 py-3.5">Cabang</th>}
            <th scope="col" className="min-w-[145px] px-3 py-3.5">Deskripsi</th>
            <th scope="col" className="min-w-[145px] px-3 py-3.5">Akun</th>
            <th scope="col" className="px-3 py-3.5 text-right">Debit</th>
            <th scope="col" className="px-3 py-3.5 text-right">Kredit</th>
            <th scope="col" className="px-3 py-3.5">Status</th>
            <th scope="col" className="px-3 py-3.5">Sumber</th>
            <th scope="col" className="min-w-[162px] px-3 py-3.5 text-center">Aksi</th>
          </tr>
        </thead>
        {journals.map(journal => (
          <tbody key={journal.id} className="border-t border-[#dce2f4] hover:bg-[#fafbff]">
            {journal.lines.map((line, index) => (
              <tr key={line.id}>
                {index === 0 && (
                  <>
                    <td rowSpan={journal.lines.length} className="whitespace-nowrap px-3 py-3.5 align-top text-[#64708b]">{formatJournalDate(journal.transactionDate)}</td>
                    <td rowSpan={journal.lines.length} className="px-3 py-3.5 align-top"><button type="button" onClick={() => onView(journal)} className="font-semibold text-[#304cff] hover:underline">{journal.transactionCode}</button>{journal.type === 'OPENING' && <span className="mt-1.5 block text-[10px] text-[#78829c]">Saldo awal</span>}</td>
                    {showBranch && <td rowSpan={journal.lines.length} className="px-3 py-3.5 align-top">{journal.branch?.code} · {journal.branch?.name}</td>}
                    <td rowSpan={journal.lines.length} className="px-3 py-3.5 align-top leading-5 text-[#303963]">{journal.description}</td>
                  </>
                )}
                <td className="px-3 py-2.5"><p className="font-medium text-[#172033]">{line.accountName}</p><p className="mt-1 text-[10px] text-[#78829c]">{line.accountCode}</p></td>
                <td className="whitespace-nowrap px-3 py-2.5 text-right tabular-nums text-[#172033]">{formatLedgerCurrency(String(line.debit), true).replace(/^Rp /, '')}</td>
                <td className="whitespace-nowrap px-3 py-2.5 text-right tabular-nums text-[#172033]">{formatLedgerCurrency(String(line.credit), true).replace(/^Rp /, '')}</td>
                {index === 0 && (
                  <>
                    <td rowSpan={journal.lines.length} className="px-3 py-3.5 align-top"><JournalStatusBadge status={journal.status} /></td>
                    <td rowSpan={journal.lines.length} className="whitespace-nowrap px-3 py-3.5 align-top text-[#64708b]">{journal.source === 'AI_AGENT' ? 'Asisten AI' : 'Manual'}</td>
                    <td rowSpan={journal.lines.length} className="px-3 py-3 align-top">
                      <div className="grid grid-cols-2 gap-1.5">
                        <button type="button" onClick={() => onView(journal)} aria-label={'Detail ' + journal.transactionCode} className={actionStyle + ' border-[#dce2f4] bg-white text-[#304cff] hover:bg-blue-50'}><Eye size={12} /> Detail</button>
                        {journal.status === 'DRAFT' && canManage(journal) ? (
                          <>
                            <button type="button" onClick={() => onEdit(journal)} aria-label={'Edit ' + journal.transactionCode} className={actionStyle + ' border-[#dce2f4] bg-white text-[#64708b] hover:bg-slate-50'}><Pencil size={12} /> Edit</button>
                            <button type="button" onClick={() => onPost(journal)} aria-label={'Posting ' + journal.transactionCode} className={actionStyle + ' border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-100'}><Send size={12} /> Posting</button>
                            {journal.type === 'GENERAL' && (
                              <button type="button" onClick={() => onDelete(journal)} aria-label={'Hapus ' + journal.transactionCode} className={actionStyle + ' border-red-200 bg-white text-red-600 hover:bg-red-50'}><Trash2 size={12} /> Hapus</button>
                            )}
                          </>
                        ) : (
                          <span className="col-span-2 inline-flex items-start justify-center gap-1.5 rounded-md bg-slate-50 px-2 py-2 text-center text-[10px] leading-4 text-[#78829c]">
                            <LockKeyhole size={12} className="mt-0.5 shrink-0" />
                            {journal.status === 'POSTED' ? 'Terkunci' : manageDeniedReason(journal)}
                          </span>
                        )}
                      </div>
                    </td>
                  </>
                )}
              </tr>
            ))}
          </tbody>
        ))}
        <tfoot className="border-t border-[#dce2f4] bg-[#f8f9fd] font-semibold text-[#172033]">
          <tr><th scope="row" colSpan={showBranch ? 5 : 4} className="px-3 py-3.5">Total halaman ini (Rp)</th><td className="whitespace-nowrap px-3 py-3.5 text-right tabular-nums">{journalNumber.format(totalDebit)}</td><td className="whitespace-nowrap px-3 py-3.5 text-right tabular-nums">{journalNumber.format(totalCredit)}</td><td colSpan={3} /></tr>
        </tfoot>
      </table>
    </div>
  );
}
