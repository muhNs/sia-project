import { FileText, Plus, Trash2 } from 'lucide-react';
import type {
  AccountOption,
  DraftJournalInput,
  DraftJournalLineInput,
  JournalTransactionValidation,
} from '../types/journal.types';

interface TransactionCardProps {
  index: number;
  value: DraftJournalInput;
  accounts: AccountOption[];
  validation: JournalTransactionValidation;
  canRemoveTransaction: boolean;
  allowAutomaticCode?: boolean;
  onChange: (value: DraftJournalInput) => void;
  onRemove: () => void;
}

const currency = new Intl.NumberFormat('id-ID');

function newLine(): DraftJournalLineInput {
  return {
    clientId: crypto.randomUUID(),
    accountCode: '',
    debit: '',
    credit: '',
  };
}

function isUsedByOtherLine(
  lines: DraftJournalLineInput[],
  currentLine: DraftJournalLineInput,
  accountCode: string,
) {
  return lines.some((line) =>
    line.clientId !== currentLine.clientId
    && line.accountCode === accountCode,
  );
}

export function TransactionCard({
  index,
  value,
  accounts,
  validation,
  canRemoveTransaction,
  allowAutomaticCode = false,
  onChange,
  onRemove,
}: TransactionCardProps) {
  function patchTransaction(patch: Partial<DraftJournalInput>) {
    onChange({ ...value, ...patch });
  }

  function patchLine(lineId: string, patch: Partial<DraftJournalLineInput>) {
    patchTransaction({
      lines: value.lines.map((line) => (line.clientId === lineId ? { ...line, ...patch } : line)),
    });
  }

  function addLine() {
    patchTransaction({ lines: [...value.lines, newLine()] });
  }

  function removeLine(lineId: string) {
    if (value.lines.length <= 2) return;
    patchTransaction({ lines: value.lines.filter((line) => line.clientId !== lineId) });
  }

  return (
    <article className="rounded-[9px] border border-[#dce2f4] bg-white px-4 py-3 max-[700px]:p-2.5">
      <div className="mb-2.5 flex items-center justify-between gap-3 rounded-md bg-[linear-gradient(110deg,#edeff8,#f5f6fb)] px-3 py-[9px] [&_small]:hidden">
        <div>
          <span className="flex items-center gap-[9px] text-sm font-bold [&_svg]:text-[#3455ff]"><FileText size={19} />Transaksi #{index + 1}</span>
          <small>Setiap kode transaksi harus seimbang secara mandiri.</small>
        </div>
        {canRemoveTransaction && (
          <button className="cursor-pointer disabled:cursor-not-allowed disabled:opacity-45 focus-visible:outline-[3px] focus-visible:outline-[#a3b0ff] focus-visible:outline-offset-2 flex items-center gap-1.5 border-0 bg-transparent text-[11px] text-[#df1111]" type="button" onClick={onRemove}>
            <Trash2 size={16} /> Hapus Transaksi
          </button>
        )}
      </div>

      <div className="mb-[14px] grid grid-cols-[1fr_.9fr_1.7fr] gap-7 max-[700px]:grid-cols-1 max-[700px]:gap-2.5">
        <label className="flex min-w-0 flex-col gap-[5px] text-[11px] font-semibold">
          <span>Kode Transaksi {allowAutomaticCode ? <small className="font-normal text-[#78829c]">(opsional)</small> : <em className="text-[#ef3030] not-italic">*</em>}</span>
          <input className="h-8 w-full min-w-0 rounded-[5px] border border-[#cfd5ee] bg-white px-2.5 py-1.5 text-[11px] font-normal text-[#151b3d] outline-none focus:border-[#5065ff] focus:shadow-[0_0_0_2px_#5065ff15]"
            value={value.transactionCode}
            onChange={(e) => patchTransaction({ transactionCode: e.target.value })}
            placeholder={allowAutomaticCode ? 'Kosongkan untuk nomor otomatis' : 'TRX-00026'}
          />
        </label>
        <label className="flex min-w-0 flex-col gap-[5px] text-[11px] font-semibold">
          <span>Tanggal <em className="text-[#ef3030] not-italic">*</em></span>
          <input className="h-8 w-full min-w-0 rounded-[5px] border border-[#cfd5ee] bg-white px-2.5 py-1.5 text-[11px] font-normal text-[#151b3d] outline-none focus:border-[#5065ff] focus:shadow-[0_0_0_2px_#5065ff15]"
            type="date"
            value={value.transactionDate}
            onChange={(e) => patchTransaction({ transactionDate: e.target.value })}
          />
        </label>
        <label className="flex min-w-0 flex-col gap-[5px] text-[11px] font-semibold">
          <span>Deskripsi <em className="text-[#ef3030] not-italic">*</em></span>
          <input className="h-8 w-full min-w-0 rounded-[5px] border border-[#cfd5ee] bg-white px-2.5 py-1.5 text-[11px] font-normal text-[#151b3d] outline-none focus:border-[#5065ff] focus:shadow-[0_0_0_2px_#5065ff15]"
            value={value.description}
            onChange={(e) => patchTransaction({ description: e.target.value })}
            placeholder="Contoh: Bayar listrik kantor"
          />
        </label>
      </div>

      <div className="overflow-auto rounded-md border border-[#e0e5f4] [&>div+div]:border-t [&>div+div]:border-[#edf0f8]">
        <div className="grid min-w-[560px] grid-cols-[minmax(180px,1.6fr)_minmax(95px,1fr)_minmax(95px,1fr)_45px] items-center gap-[22px] px-3 py-[5px] [&_input]:text-right bg-[#f0f2f9] font-bold">
          <span>Akun</span>
          <span>Debit</span>
          <span>Kredit</span>
          <span>Aksi</span>
        </div>
        {value.lines.map((line, lineIndex) => (
          <div className="grid min-w-[560px] grid-cols-[minmax(180px,1.6fr)_minmax(95px,1fr)_minmax(95px,1fr)_45px] items-center gap-[22px] px-3 py-[5px] [&_input]:text-right" key={line.clientId}>
            <select className="h-8 w-full min-w-0 rounded-[5px] border border-[#cfd5ee] bg-white px-2.5 py-1.5 text-[11px] font-normal text-[#151b3d] outline-none focus:border-[#5065ff] focus:shadow-[0_0_0_2px_#5065ff15]"
              value={line.accountCode}
              aria-label={'Akun baris ' + (lineIndex + 1)}
              onChange={(e) => patchLine(line.clientId, { accountCode: e.target.value })}
            >
              <option value="">Pilih akun...</option>
              {accounts.filter((account) => !isUsedByOtherLine(value.lines, line, account.code)).map((account) => (
                <option key={account.code} value={account.code}>
                  {account.code} — {account.name}
                </option>
              ))}
            </select>
            <input className="h-8 w-full min-w-0 rounded-[5px] border border-[#cfd5ee] bg-white px-2.5 py-1.5 text-[11px] font-normal text-[#151b3d] outline-none focus:border-[#5065ff] focus:shadow-[0_0_0_2px_#5065ff15]"
              inputMode="decimal"
              type="number"
              min="0"
              step="0.01"
              aria-label={'Debit baris ' + (lineIndex + 1)}
              placeholder="0"
              value={line.debit}
              onChange={(e) =>
                patchLine(line.clientId, {
                  debit: e.target.value === '' ? '' : Number(e.target.value),
                  credit: e.target.value !== '' && Number(e.target.value) > 0 ? 0 : line.credit,
                })
              }
            />
            <input className="h-8 w-full min-w-0 rounded-[5px] border border-[#cfd5ee] bg-white px-2.5 py-1.5 text-[11px] font-normal text-[#151b3d] outline-none focus:border-[#5065ff] focus:shadow-[0_0_0_2px_#5065ff15]"
              inputMode="decimal"
              type="number"
              min="0"
              step="0.01"
              aria-label={'Kredit baris ' + (lineIndex + 1)}
              placeholder="0"
              value={line.credit}
              onChange={(e) =>
                patchLine(line.clientId, {
                  credit: e.target.value === '' ? '' : Number(e.target.value),
                  debit: e.target.value !== '' && Number(e.target.value) > 0 ? 0 : line.debit,
                })
              }
            />
            <button
              className="cursor-pointer disabled:cursor-not-allowed disabled:opacity-45 focus-visible:outline-[3px] focus-visible:outline-[#a3b0ff] focus-visible:outline-offset-2 inline-flex items-center justify-center border-0 bg-transparent p-0.5 text-[red]"
              type="button"
              disabled={value.lines.length <= 2}
              onClick={() => removeLine(line.clientId)}
              aria-label="Hapus baris akun"
            >
              <Trash2 size={16} />
            </button>
          </div>
        ))}
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
        <button className="cursor-pointer disabled:cursor-not-allowed disabled:opacity-45 focus-visible:outline-[3px] focus-visible:outline-[#a3b0ff] focus-visible:outline-offset-2 inline-flex items-center justify-center gap-[7px] rounded-md border border-[#6578ff] bg-white px-2 py-1 text-[11px] font-semibold whitespace-nowrap text-[#2446ff]" type="button" onClick={addLine}>
          <Plus size={16} /> Tambah Baris Akun
        </button>
        <div className="flex gap-4 rounded-[5px] bg-[#eef0fa] px-2.5 py-1.5 text-[11px] [&_strong]:ml-[14px] max-[700px]:flex-wrap">
          <span>Total Debit <strong>Rp {currency.format(validation.totalDebit)}</strong></span>
          <span>Total Kredit <strong>Rp {currency.format(validation.totalCredit)}</strong></span>
        </div>
      </div>

      {!validation.isValid && validation.errors.length > 0 && (
        <div className="mt-2.5 flex flex-col gap-[3px] text-[10px] text-[#a73c32]">
          {validation.errors.map((error) => (
            <span key={error}>• {error}</span>
          ))}
        </div>
      )}
    </article>
  );
}
