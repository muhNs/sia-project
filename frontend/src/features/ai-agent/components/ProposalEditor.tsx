import { Plus, Save, Trash2, X } from 'lucide-react';
import { useId } from 'react';
import type {
  AccountOption,
  DraftJournalInput,
  JournalTransactionValidation,
} from '@/features/journals/types/journal.types';
import { formatRp } from '@/utils/format';

interface ProposalEditorProps {
  transaction: DraftJournalInput;
  accounts: AccountOption[];
  validation: JournalTransactionValidation;
  saving: boolean;
  onChange: (transaction: DraftJournalInput) => void;
  onCancel: () => void;
  onSave: () => void;
}

export function ProposalEditor({
  transaction,
  accounts,
  validation,
  saving,
  onChange,
  onCancel,
  onSave,
}: ProposalEditorProps) {
  const editorId = useId();
  const errorId = `${editorId}-errors`;

  function patchTransaction(patch: Partial<DraftJournalInput>) {
    onChange({ ...transaction, ...patch });
  }

  function patchLine(clientId: string, patch: Partial<DraftJournalInput['lines'][number]>) {
    patchTransaction({
      lines: transaction.lines.map((line) => line.clientId === clientId ? { ...line, ...patch } : line),
    });
  }

  function addLine() {
    patchTransaction({
      lines: [
        ...transaction.lines,
        { clientId: crypto.randomUUID(), accountCode: '', debit: '', credit: '' },
      ],
    });
  }

  function removeLine(clientId: string) {
    if (transaction.lines.length <= 2) return;
    patchTransaction({ lines: transaction.lines.filter((line) => line.clientId !== clientId) });
  }

  return (
    <form
      className="space-y-4 border-t border-indigo-100 bg-indigo-50/30 p-3 sm:p-4"
      onSubmit={(event) => {
        event.preventDefault();
        onSave();
      }}
      aria-describedby={!validation.isValid ? errorId : undefined}
    >
      <div className="grid gap-3 min-[386px]:grid-cols-[minmax(0,1fr)_10rem]">
        <div className="min-w-0">
          <label htmlFor={`${editorId}-description`} className="text-xs font-bold text-slate-700">Keterangan transaksi</label>
          <input
            id={`${editorId}-description`}
            name="description"
            required
            value={transaction.description}
            onChange={(event) => patchTransaction({ description: event.target.value })}
            className="mt-1.5 min-h-11 w-full min-w-0 rounded-lg border border-slate-300 bg-white px-3 text-base font-normal text-slate-900 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
          />
        </div>
        <div>
          <label htmlFor={`${editorId}-date`} className="text-xs font-bold text-slate-700">Tanggal efektif</label>
          <input
            id={`${editorId}-date`}
            name="transaction-date"
            required
            type="date"
            value={transaction.transactionDate}
            onChange={(event) => patchTransaction({ transactionDate: event.target.value })}
            className="mt-1.5 min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 text-base font-normal text-slate-900 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
          />
        </div>
      </div>

      <div className="space-y-3">
        {transaction.lines.map((line, index) => (
          <fieldset key={line.clientId} className="rounded-xl border border-slate-200 bg-white p-3">
            <legend className="px-1 text-xs font-bold text-slate-600">Baris {index + 1}</legend>
            <div className="grid min-w-0 gap-3 min-[386px]:grid-cols-2 sm:grid-cols-[minmax(0,1fr)_8.5rem_8.5rem_auto]">
              <div className="min-w-0 min-[386px]:col-span-2 sm:col-span-1">
                <label htmlFor={`${editorId}-account-${line.clientId}`} className="text-xs font-semibold text-slate-600">Akun CoA</label>
                <select
                  id={`${editorId}-account-${line.clientId}`}
                  name={`account-${index + 1}`}
                  required
                  value={line.accountCode}
                  onChange={(event) => patchLine(line.clientId, { accountCode: event.target.value })}
                  className="mt-1 min-h-11 w-full min-w-0 rounded-lg border border-slate-300 bg-white px-3 text-base text-slate-900 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
                >
                  <option value="">Pilih akun CoA…</option>
                  {accounts.filter((account) => account.status === 'ACTIVE').map((account) => (
                    <option key={account.code} value={account.code}>{account.code} — {account.name}</option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor={`${editorId}-debit-${line.clientId}`} className="text-xs font-semibold text-slate-600">Debit</label>
                <input
                  id={`${editorId}-debit-${line.clientId}`}
                  name={`debit-${index + 1}`}
                  type="number"
                  inputMode="decimal"
                  min="0"
                  step="0.01"
                  value={line.debit}
                  onChange={(event) => patchLine(line.clientId, {
                    debit: event.target.value === '' ? '' : Number(event.target.value),
                    credit: Number(event.target.value) > 0 ? 0 : line.credit,
                  })}
                  className="mt-1 min-h-11 w-full min-w-0 rounded-lg border border-slate-300 px-3 text-right text-base tabular-nums outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
                  placeholder="0"
                />
              </div>
              <div>
                <label htmlFor={`${editorId}-credit-${line.clientId}`} className="text-xs font-semibold text-slate-600">Kredit</label>
                <input
                  id={`${editorId}-credit-${line.clientId}`}
                  name={`credit-${index + 1}`}
                  type="number"
                  inputMode="decimal"
                  min="0"
                  step="0.01"
                  value={line.credit}
                  onChange={(event) => patchLine(line.clientId, {
                    credit: event.target.value === '' ? '' : Number(event.target.value),
                    debit: Number(event.target.value) > 0 ? 0 : line.debit,
                  })}
                  className="mt-1 min-h-11 w-full min-w-0 rounded-lg border border-slate-300 px-3 text-right text-base tabular-nums outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
                  placeholder="0"
                />
              </div>
              <button
                type="button"
                disabled={transaction.lines.length <= 2}
                onClick={() => removeLine(line.clientId)}
                className="mt-auto grid size-11 place-items-center rounded-lg text-rose-600 transition hover:bg-rose-50 disabled:cursor-not-allowed disabled:text-slate-300"
                aria-label={`Hapus baris ${index + 1}`}
              >
                <Trash2 size={17} aria-hidden="true" />
              </button>
            </div>
          </fieldset>
        ))}
      </div>

      <button type="button" onClick={addLine} className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 text-sm font-semibold text-indigo-700 hover:bg-indigo-50">
        <Plus size={16} aria-hidden="true" /> Tambah baris
      </button>

      <div className={`rounded-xl border p-3 ${validation.isValid ? 'border-emerald-200 bg-emerald-50' : 'border-rose-200 bg-rose-50'}`}>
        <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
          <p className={`font-bold ${validation.isValid ? 'text-emerald-800' : 'text-rose-800'}`}>
            {validation.isValid ? 'Debit dan kredit seimbang' : 'Perbaiki jurnal sebelum menyimpan'}
          </p>
          <span className="tabular-nums text-slate-700">
            Debit {formatRp(validation.totalDebit)} · Kredit {formatRp(validation.totalCredit)}
          </span>
        </div>
        {!validation.isValid && (
          <ul id={errorId} className="mt-2 list-disc space-y-1 pl-5 text-sm text-rose-800" role="alert">
            {validation.errors.map((error) => <li key={error}>{error}</li>)}
          </ul>
        )}
      </div>

      <div className="flex flex-wrap justify-end gap-2">
        <button type="button" disabled={saving} onClick={onCancel} className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 text-sm font-semibold text-slate-700 hover:bg-slate-100">
          <X size={16} aria-hidden="true" /> Batal
        </button>
        <button type="submit" disabled={saving || !validation.isValid} className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-[#4F39F6] px-4 text-sm font-bold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-300">
          <Save size={16} aria-hidden="true" /> {saving ? 'Menyimpan perubahan…' : 'Simpan perubahan'}
        </button>
      </div>
    </form>
  );
}
