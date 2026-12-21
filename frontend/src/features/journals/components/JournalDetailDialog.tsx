import { formatLedgerCurrency } from '@/features/ledger/ledger.format';
import { CheckCircle2, Info, LockKeyhole, Pencil, Send } from 'lucide-react';
import { Modal } from '@/components/ui/Modal';
import type { Journal } from '../types/journal.types';
import { formatJournalDate, getJournalTotals, journalNumber } from '../journal.helpers';
import { JournalStatusBadge } from './JournalStatusBadge';

interface JournalDetailDialogProps {
  journal: Journal;
  onClose: () => void;
  onEdit: () => void;
  onPost: () => void;
  canManage?: boolean;
  manageDeniedReason?: string;
}

export function JournalDetailDialog({
  journal,
  onClose,
  onEdit,
  onPost,
  canManage = true,
  manageDeniedReason = 'Hanya pembuat jurnal umum yang dapat mengelola draft ini.',
}: JournalDetailDialogProps) {
  const totals = getJournalTotals(journal);
  const isDraft = journal.status === 'DRAFT';
  const balanced = totals.debit === totals.credit && totals.debit > 0n;

  return (
    <Modal
      open
      onClose={onClose}
      title={'Detail Jurnal · ' + journal.transactionCode}
      description={journal.description}
      maxWidthClass="sm:max-w-4xl"
      footer={
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="flex items-center gap-2 text-xs text-slate-500">
            {isDraft && canManage ? <Pencil size={14} /> : <LockKeyhole size={14} />}
            {isDraft
              ? canManage
                ? 'Draft dapat diedit sebelum diposting.'
                : manageDeniedReason
              : 'Jurnal sudah diposting dan terkunci.'}
          </span>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={onClose} className="rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-600 hover:bg-slate-50">Tutup</button>
            {isDraft && canManage && (
              <>
                <button type="button" onClick={onEdit} className="inline-flex items-center gap-2 rounded-lg border border-[#cfd5ee] bg-white px-4 py-2.5 text-xs font-semibold text-[#304cff] hover:bg-blue-50"><Pencil size={14} /> Edit Draft</button>
                <button type="button" onClick={onPost} className="inline-flex items-center gap-2 rounded-lg bg-[#4058ed] px-4 py-2.5 text-xs font-semibold text-white hover:bg-[#3049db]"><Send size={14} /> Posting Jurnal</button>
              </>
            )}
          </div>
        </div>
      }
    >
      {journal.branch && <p className="mb-3 text-sm text-slate-600">{journal.branch.code} · {journal.branch.name}</p>}
      <dl className="mb-5 grid grid-cols-2 gap-4 rounded-xl border border-[#e6eaf2] bg-[#f8f9fd] p-4 sm:grid-cols-3 lg:grid-cols-5">
        <div><dt className="mb-1.5 text-[11px] text-slate-500">Tanggal transaksi</dt><dd className="text-xs font-semibold text-[#172033]">{formatJournalDate(journal.transactionDate)}</dd></div>
        <div><dt className="mb-1.5 text-[11px] text-slate-500">Jenis jurnal</dt><dd className="text-xs font-semibold text-[#172033]">{journal.type === 'OPENING' ? 'Saldo Awal' : 'Jurnal Umum'}</dd></div>
        <div><dt className="mb-1.5 text-[11px] text-slate-500">Pembuat Jurnal</dt><dd className="break-words text-xs font-semibold text-[#172033]">{journal.createdByName || '—'}</dd></div>
        <div><dt className="mb-1.5 text-[11px] text-slate-500">Sumber</dt><dd className="text-xs font-semibold text-[#172033]">{journal.source === 'AI_AGENT' ? 'Asisten AI' : 'Manual'}</dd></div>
        <div><dt className="mb-1.5 text-[11px] text-slate-500">Status</dt><dd><JournalStatusBadge status={journal.status} /></dd></div>
      </dl>

      <div className="overflow-x-auto rounded-lg border border-[#e1e6f5]">
        <table className="w-full min-w-[520px] text-left text-xs">
          <thead className="bg-[#f0f2fa] text-[#303963]">
            <tr><th scope="col" className="px-4 py-3">Kode Akun</th><th scope="col" className="px-4 py-3">Nama Akun</th><th scope="col" className="px-4 py-3 text-right">Debit</th><th scope="col" className="px-4 py-3 text-right">Kredit</th></tr>
          </thead>
          <tbody className="divide-y divide-[#edf0f8]">
            {journal.lines.map(line => (
              <tr key={line.id}>
                <td className="px-4 py-3 text-slate-500">{line.accountCode}</td>
                <td className="px-4 py-3 font-medium text-[#172033]">{line.accountName}</td>
                <td className="whitespace-nowrap px-4 py-3 text-right tabular-nums">{formatLedgerCurrency(String(line.debit), true).replace(/^Rp /, '')}</td>
                <td className="whitespace-nowrap px-4 py-3 text-right tabular-nums">{formatLedgerCurrency(String(line.credit), true).replace(/^Rp /, '')}</td>
              </tr>
            ))}
          </tbody>
          <tfoot className="border-t border-[#dce2f4] bg-[#f8f9fd] font-semibold text-[#172033]">
            <tr><th scope="row" colSpan={2} className="px-4 py-3">Total (Rp)</th><td className="whitespace-nowrap px-4 py-3 text-right tabular-nums">{journalNumber.format(totals.debit)}</td><td className="whitespace-nowrap px-4 py-3 text-right tabular-nums">{journalNumber.format(totals.credit)}</td></tr>
          </tfoot>
        </table>
      </div>
      <p className={'mt-4 flex items-center gap-2 rounded-lg px-3 py-2.5 text-xs ' + (balanced ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-700')}>
        {balanced ? <CheckCircle2 size={15} /> : <Info size={15} />}
        {balanced ? 'Total debit dan kredit seimbang.' : 'Total debit dan kredit belum seimbang.'}
      </p>
    </Modal>
  );
}
