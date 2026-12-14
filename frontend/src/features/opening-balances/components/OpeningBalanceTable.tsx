import { formatAmountInput, hasOpeningAmount } from '../hooks/useOpeningBalanceForm';
import type { OpeningBalanceFormRow } from '../types/openingBalance.types';

interface Props {
  rows: OpeningBalanceFormRow[];
  onChange: (accountCode: string, side: 'debit' | 'credit', value: string) => void;
  readOnly?: boolean;
}

function groupLabel(group: OpeningBalanceFormRow['group']) {
  return {
    ASSET: 'Aset',
    LIABILITY: 'Liabilitas',
    EQUITY: 'Ekuitas',
    REVENUE: 'Pendapatan',
    EXPENSE: 'Beban',
  }[group];
}

function normalBalanceLabel(value: OpeningBalanceFormRow['normalBalance']) {
  return value === 'DEBIT' ? 'Debit' : 'Kredit';
}

const amountInputClass = 'h-10 w-full rounded-lg border border-slate-200 px-3 text-right text-sm tabular-nums outline-none transition placeholder:text-slate-300 focus-visible:border-indigo-500 focus-visible:ring-2 focus-visible:ring-indigo-100 disabled:cursor-not-allowed disabled:border-slate-100 disabled:bg-slate-100 disabled:text-slate-400';

export function OpeningBalanceTable({ rows, onChange, readOnly = false }: Props) {
  return (
    <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
      <div className="overflow-x-auto" role="region" aria-label="Daftar akun saldo awal" tabIndex={0}>
        <table className="min-w-[920px] divide-y divide-slate-200 text-sm">
          <caption className="sr-only">Daftar akun CoA aktif beserta nilai debit atau kredit saldo awal</caption>
          <thead className="bg-slate-50">
            <tr>
              <th scope="col" className="px-4 py-3 text-left font-semibold text-slate-600">Kode Akun</th>
              <th scope="col" className="px-4 py-3 text-left font-semibold text-slate-600">Nama Akun</th>
              <th scope="col" className="px-4 py-3 text-left font-semibold text-slate-600">Kelompok</th>
              <th scope="col" className="px-4 py-3 text-left font-semibold text-slate-600">Saldo Normal</th>
              <th scope="col" className="px-4 py-3 text-right font-semibold text-slate-600">Debit (Rp)</th>
              <th scope="col" className="px-4 py-3 text-right font-semibold text-slate-600">Kredit (Rp)</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((row) => {
              const debitDisabled = readOnly || hasOpeningAmount(row.credit);
              const creditDisabled = readOnly || hasOpeningAmount(row.debit);
              return (
                <tr key={row.code} className="hover:bg-slate-50/70">
                  <td className="whitespace-nowrap px-4 py-3 font-semibold text-slate-800">{row.code}</td>
                  <td className="min-w-[220px] px-4 py-3 text-slate-700">{row.name}</td>
                  <td className="whitespace-nowrap px-4 py-3 text-slate-500">{groupLabel(row.group)}</td>
                  <td className="whitespace-nowrap px-4 py-3 text-slate-500">{normalBalanceLabel(row.normalBalance)}</td>
                  <td className="min-w-[170px] px-4 py-2">
                    <input
                      type="text"
                      name={`lines.${row.code}.debit`}
                      inputMode="decimal"
                      autoComplete="off"
                      maxLength={24}
                      disabled={debitDisabled}
                      aria-label={`Debit ${row.code} ${row.name}`}
                      aria-describedby="opening-amount-help"
                      value={formatAmountInput(row.debit)}
                      onChange={(event) => onChange(row.code, 'debit', event.target.value)}
                      placeholder="0"
                      className={amountInputClass}
                    />
                  </td>
                  <td className="min-w-[170px] px-4 py-2">
                    <input
                      type="text"
                      name={`lines.${row.code}.credit`}
                      inputMode="decimal"
                      autoComplete="off"
                      maxLength={24}
                      disabled={creditDisabled}
                      aria-label={`Kredit ${row.code} ${row.name}`}
                      aria-describedby="opening-amount-help"
                      value={formatAmountInput(row.credit)}
                      onChange={(event) => onChange(row.code, 'credit', event.target.value)}
                      placeholder="0"
                      className={amountInputClass}
                    />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {rows.length === 0 && (
        <div className="px-6 py-12 text-center text-sm text-slate-500">
          Tidak ada akun CoA aktif yang cocok dengan filter.
        </div>
      )}
    </div>
  );
}
