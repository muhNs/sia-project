import { journalNumber } from '../journal.helpers';
import { CheckCircle2, CircleAlert, Info } from 'lucide-react';
import type { DraftJournalInput, JournalTransactionValidation } from '../types/journal.types';

interface BatchSummaryProps {
  transactions: DraftJournalInput[];
  validations: JournalTransactionValidation[];
}



export function BatchSummary({ transactions, validations }: BatchSummaryProps) {
  const totalLines = transactions.reduce((sum, transaction) => sum + transaction.lines.length, 0);
  const totalDebit = validations.reduce((sum, validation) => sum + validation.totalDebit, 0n);
  const totalCredit = validations.reduce((sum, validation) => sum + validation.totalCredit, 0n);
  const allValid = validations.length > 0 && validations.every((validation) => validation.isValid);

  return (
    <aside className="rounded-[9px] border border-[#e0e7fa] bg-[#f6f9ff] p-[14px]">
      <div className="flex items-center gap-2.5 rounded-md bg-[#eaf0ff] p-3 text-sm font-bold [&_svg]:text-[#3455ff]"><Info size={20} />Ringkasan Input</div>
      <dl className="p-2 [&>div]:my-[14px] [&>div]:flex [&>div]:justify-between [&>div]:gap-2.5 [&>div]:text-[11px] [&_dd]:m-0 [&_dd]:font-bold">
        <div><dt>Total Transaksi</dt><dd>{transactions.length}</dd></div>
        <div><dt>Total Baris Jurnal</dt><dd>{totalLines}</dd></div>
        <div className="border-t border-[#dce4f6]" />
        <div><dt>Total Debit (Keseluruhan)</dt><dd>Rp {journalNumber.format(totalDebit)}</dd></div>
        <div><dt>Total Kredit (Keseluruhan)</dt><dd>Rp {journalNumber.format(totalCredit)}</dd></div>
      </dl>

      <div className={`flex gap-3 rounded-md p-[14px] text-[11px] leading-[1.7] [&_svg]:mt-0.5 [&_svg]:shrink-0 [&_span]:mt-[5px] [&_span]:block ${allValid ? "bg-[#e0f7e7] text-[#17663c]" : "bg-[#fff4db] text-[#8a5d12]"}`}>
        {allValid ? <CheckCircle2 size={20} /> : <CircleAlert size={20} />}
        <div>
          <strong>{allValid ? 'Semua transaksi telah seimbang.' : 'Masih ada transaksi yang perlu diperbaiki.'}</strong>
          <span>
            {allValid
              ? 'Setiap kode transaksi memiliki total debit dan kredit yang sama.'
              : 'Periksa field wajib, akun, dan keseimbangan setiap transaksi.'}
          </span>
        </div>
      </div>
    </aside>
  );
}
