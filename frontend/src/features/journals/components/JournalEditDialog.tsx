import { useId, useState } from 'react';
import { Save } from 'lucide-react';
import { Modal } from '@/components/ui/Modal';
import type { AccountOption, Journal, JournalDraftPayload } from '../types/journal.types';
import { draftFromJournal } from '../journal.helpers';
import { validateJournal } from '../journal.validation';
import { TransactionCard } from './TransactionCard';

interface JournalEditDialogProps {
  journal: Journal;
  accounts: AccountOption[];
  existingCodes: string[];
  onClose: () => void;
  onSave: (input: JournalDraftPayload) => void;
  saving?: boolean;
  error?: string;
}

export function JournalEditDialog({ journal, accounts, existingCodes, onClose, onSave, saving = false, error = '' }: JournalEditDialogProps) {
  const formId = useId();
  const [draft, setDraft] = useState(() => draftFromJournal(journal));
  const validation = validateJournal(draft, accounts);
  const duplicate = existingCodes.some(code => code.toLowerCase() === draft.transactionCode.trim().toLowerCase());
  const canSave = validation.isValid && Boolean(draft.transactionCode.trim()) && !duplicate;

  function submit() {
    if (!canSave) return;
    onSave({
      transactionCode: draft.transactionCode.trim(),
      transactionDate: draft.transactionDate,
      description: draft.description.trim(),
      lines: draft.lines.map(line => ({
        accountCode: line.accountCode,
        debit: Number(line.debit) || 0,
        credit: Number(line.credit) || 0,
      })),
    });
  }

  return (
    <Modal
      open
      onClose={onClose}
      title={'Edit Draft · ' + journal.transactionCode}
      description="Perbarui informasi transaksi dan rincian akun."
      maxWidthClass="sm:max-w-4xl"
      footer={
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-[11px] text-slate-500">Perubahan tetap berstatus DRAFT.</p>
          <div className="flex gap-2">
            <button type="button" onClick={onClose} className="rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-600 hover:bg-slate-50">Batal</button>
            <button type="submit" form={formId} disabled={!canSave || saving} className="inline-flex items-center gap-2 rounded-lg bg-[#4058ed] px-4 py-2.5 text-xs font-semibold text-white hover:bg-[#3049db] disabled:cursor-not-allowed disabled:opacity-40"><Save size={15} /> {saving ? 'Menyimpan…' : 'Simpan Perubahan'}</button>
          </div>
        </div>
      }
    >
      <form id={formId} onSubmit={event => { event.preventDefault(); submit(); }} className="text-xs text-[#172033]">
        <TransactionCard index={0} value={draft} accounts={accounts} validation={validation} canRemoveTransaction={false} onChange={setDraft} onRemove={() => undefined} />
        {!draft.transactionCode.trim() && <p role="alert" className="mt-3 text-xs text-red-600">Kode transaksi wajib diisi.</p>}
        {duplicate && <p role="alert" className="mt-3 text-xs text-red-600">Kode transaksi sudah digunakan oleh jurnal lain.</p>}
        {error && <p role="alert" className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-xs text-red-700">{error}</p>}
      </form>
    </Modal>
  );
}
