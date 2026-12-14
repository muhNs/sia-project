import { ArrowDownLeft, ArrowUpRight, Landmark, WalletCards } from 'lucide-react';
import { balanceSideLabel, formatLedgerCurrency } from '../ledger.format';
import type { BalanceSide, LedgerSummary as LedgerSummaryType } from '../types/ledger.types';

interface LedgerSummaryProps {
  summary: LedgerSummaryType;
}

export function LedgerSummary({ summary }: LedgerSummaryProps) {
  const items: Array<{
    label: string;
    value: string;
    side?: BalanceSide;
    icon: typeof Landmark;
  }> = [
    { label: 'Saldo Awal', value: summary.openingBalance, side: summary.openingBalanceSide, icon: Landmark },
    { label: 'Total Debit', value: summary.totalDebit, icon: ArrowDownLeft },
    { label: 'Total Kredit', value: summary.totalCredit, icon: ArrowUpRight },
    { label: 'Saldo Akhir', value: summary.closingBalance, side: summary.closingBalanceSide, icon: WalletCards },
  ];

  return (
    <section aria-label="Ringkasan buku besar" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {items.map(({ label, value, side, icon: Icon }) => (
        <article key={label} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
              <Icon className="h-5 w-5" />
            </div>
            <span className="text-sm font-medium text-slate-500">{label}</span>
          </div>
          <p className="mt-4 text-xl font-semibold tracking-tight text-slate-900 tabular-nums">
            {formatLedgerCurrency(value)}
          </p>
          {side !== undefined && (
            <p className="mt-1 text-xs font-medium text-slate-500">Sisi: {balanceSideLabel(side)}</p>
          )}
        </article>
      ))}
    </section>
  );
}
