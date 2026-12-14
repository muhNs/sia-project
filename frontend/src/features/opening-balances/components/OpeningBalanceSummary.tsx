import { AlertTriangle, CheckCircle2, Info, LockKeyhole } from 'lucide-react';
import type {
  OpeningBalanceStatus,
  OpeningBalanceSummary as Summary,
} from '../types/openingBalance.types';

function formatMinorCurrency(value: bigint): string {
  const negative = value < 0n;
  const absolute = negative ? -value : value;
  const whole = absolute / 100n;
  const fraction = String(absolute % 100n).padStart(2, '0');
  return `${negative ? '-' : ''}Rp ${new Intl.NumberFormat('id-ID').format(whole)},${fraction}`;
}

interface Props {
  summary: Summary;
  count: number;
  status?: OpeningBalanceStatus;
}

export function OpeningBalanceSummary({ summary, count, status }: Props) {
  const absoluteDifference = summary.difference < 0n ? -summary.difference : summary.difference;
  return (
    <aside className="space-y-4 xl:sticky xl:top-0">
      <div className="rounded-xl border border-[#e6eaf2] bg-white p-5">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-800">
          <Info aria-hidden="true" size={17} className="text-blue-500" />
          Ringkasan saldo awal
        </h2>
        <p className="mt-2 text-[11px] text-slate-400">Total mencakup seluruh akun CoA, termasuk yang sedang difilter.</p>
        <dl className="mt-5 space-y-4 text-xs">
          {[
            ['Akun terisi', `${count} akun`],
            ['Total debit', formatMinorCurrency(summary.totalDebit)],
            ['Total kredit', formatMinorCurrency(summary.totalCredit)],
            ['Selisih', formatMinorCurrency(absoluteDifference)],
          ].map(([label, value]) => (
            <div key={label} className="flex justify-between gap-3 border-b border-slate-100 pb-3">
              <dt className="text-slate-500">{label}</dt>
              <dd className="text-right font-semibold tabular-nums text-slate-800">{value}</dd>
            </div>
          ))}
        </dl>
        <div
          role="status"
          aria-live="polite"
          className={`mt-4 flex gap-2 rounded-lg p-3 text-xs ${summary.isBalanced ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-800'}`}
        >
          {summary.isBalanced
            ? <CheckCircle2 aria-hidden="true" size={17} className="shrink-0" />
            : <AlertTriangle aria-hidden="true" size={17} className="shrink-0" />}
          <div>
            <strong>{summary.isBalanced ? 'Saldo seimbang' : 'Belum seimbang'}</strong>
            <p className="mt-1 leading-relaxed">Debit dan kredit harus sama serta lebih dari nol.</p>
          </div>
        </div>
      </div>

      <p className={`flex gap-2 rounded-xl border p-4 text-xs leading-6 ${status === 'POSTED' ? 'border-emerald-200 bg-emerald-50 text-emerald-800' : 'border-blue-100 bg-blue-50/50 text-slate-600'}`}>
        {status === 'POSTED' && <LockKeyhole aria-hidden="true" size={16} className="mt-1 shrink-0" />}
        {status === 'POSTED'
          ? 'Saldo awal sudah diposting dan terkunci sebagai jurnal pembuka resmi di buku besar.'
          : status === 'DRAFT'
            ? 'Draft tersimpan. Simpan & Posting akan memperbarui lalu mengunci jurnal pembuka.'
            : 'Saldo awal belum tersimpan. Tombol utama aktif setelah minimal dua akun terisi dan saldo seimbang.'}
      </p>
    </aside>
  );
}
