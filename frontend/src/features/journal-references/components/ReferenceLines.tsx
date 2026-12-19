import { formatLedgerCurrency } from '@/features/ledger/ledger.format';
import type { ReferenceLine, ReferenceDetail } from '../types/reference.types';

export function ReferenceLines({ lines, historical = false }: { lines: Array<ReferenceLine | ReferenceDetail['lines'][number]>; historical?: boolean }) {
  return <div className="overflow-x-auto rounded-lg border border-slate-200">
    <table className="min-w-full divide-y divide-slate-200 text-sm">
      <caption className="sr-only">Baris referensi jurnal</caption>
      <thead className="bg-slate-50"><tr>
        <th scope="col" className="px-3 py-2 text-left">{historical ? 'Kode tersimpan' : 'Akun'}</th>
        {historical && <th scope="col" className="px-3 py-2 text-left">Akun saat ini</th>}
        <th scope="col" className="px-3 py-2 text-right">Debit</th>
        <th scope="col" className="px-3 py-2 text-right">Kredit</th>
      </tr></thead>
      <tbody className="divide-y divide-slate-100">
        {lines.map((line, index) => <tr key={index}>
          <td className="px-3 py-2">{line.accountCode}</td>
          {historical && 'currentAccountCode' in line && <td className="px-3 py-2">
            {line.currentAccountCode ? [line.currentAccountCode, line.currentAccountName].filter(Boolean).join(' · ') : 'Tidak ditemukan'}
            {!line.accountActive && line.currentAccountCode && <p className="text-xs text-amber-800">Nonaktif</p>}
          </td>}
          <td className="whitespace-nowrap px-3 py-2 text-right tabular-nums">{formatLedgerCurrency(line.debit)}</td>
          <td className="whitespace-nowrap px-3 py-2 text-right tabular-nums">{formatLedgerCurrency(line.credit)}</td>
        </tr>)}
      </tbody>
    </table>
  </div>;
}
