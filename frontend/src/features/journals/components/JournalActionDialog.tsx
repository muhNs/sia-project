import { Info, Send, Trash2 } from 'lucide-react';
import { Modal } from '@/components/ui/Modal';
import type { Journal } from '../types/journal.types';
import { formatJournalDate, getJournalTotals, journalNumber } from '../journal.helpers';

interface JournalActionDialogProps {
  action: 'post' | 'delete';
  journal: Journal;
  onClose: () => void;
  onConfirm: () => void;
  busy?: boolean;
  error?: string;
}

export function JournalActionDialog({ action, journal, onClose, onConfirm, busy = false, error = '' }: JournalActionDialogProps) {
  const posting = action === 'post';
  const postingOpeningBalance = posting && journal.type === 'OPENING';
  const total = getJournalTotals(journal).debit;
  return (
    <Modal
      open
      onClose={onClose}
      title={posting ? 'Posting jurnal ini?' : 'Hapus jurnal draft?'}
      description={posting ? 'Periksa kembali transaksi sebelum mengubah statusnya.' : 'Jurnal ini akan dihapus dari daftar.'}
      maxWidthClass="sm:max-w-lg"
      footer={
        <div className="flex justify-end gap-2">
          <button type="button" disabled={busy} onClick={onClose} className="rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-600 hover:bg-slate-50 disabled:cursor-wait disabled:opacity-50">Batal</button>
          <button
            type="button"
            disabled={busy}
            onClick={onConfirm}
            className={'inline-flex items-center gap-2 rounded-lg px-4 py-2.5 text-xs font-semibold text-white disabled:cursor-wait disabled:opacity-60 ' + (posting ? 'bg-[#4058ed] hover:bg-[#3049db]' : 'bg-red-600 hover:bg-red-700')}
          >
            {posting ? <Send size={14} /> : <Trash2 size={14} />}
            {busy ? 'Memproses…' : posting ? 'Ya, Posting Jurnal' : 'Ya, Hapus Draft'}
          </button>
        </div>
      }
    >
      <div className="rounded-xl border border-[#e1e6f5] bg-[#f8f9fd] p-4">
        <p className="text-xs font-semibold text-[#304cff]">{journal.transactionCode}</p>
        <p className="mt-2 text-sm font-semibold text-[#172033]">{journal.description}</p>
        <div className="mt-3 flex flex-wrap justify-between gap-2 text-xs text-slate-500">
          <span>{formatJournalDate(journal.transactionDate)}</span>
          <span className="font-semibold text-[#172033]">Rp {journalNumber.format(total)}</span>
        </div>
      </div>
      <p className={'mt-4 flex items-start gap-2 rounded-lg p-3 text-xs leading-5 ' + (posting ? 'bg-blue-50 text-blue-700' : 'bg-red-50 text-red-700')}>
        <Info size={16} className="mt-0.5 shrink-0" />
        {posting
          ? postingOpeningBalance
            ? 'Saldo awal akan diposting melalui endpoint khusus Saldo Awal dan setelahnya hanya dapat dilihat.'
            : 'Status jurnal akan menjadi POSTED. Jurnal yang sudah diposting hanya dapat dilihat.'
          : 'Pastikan draft yang dipilih sudah benar sebelum menghapusnya.'}
      </p>
      {error && <p role="alert" className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-xs text-red-700">{error}</p>}
    </Modal>
  );
}
