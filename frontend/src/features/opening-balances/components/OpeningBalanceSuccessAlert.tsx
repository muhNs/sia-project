import { CheckCircle2, X } from 'lucide-react';
import type { OpeningBalanceSavedDraft } from '../types/openingBalance.types';

interface Props {
  result: OpeningBalanceSavedDraft;
  onClose: () => void;
}

export function OpeningBalanceSuccessAlert({ result, onClose }: Props) {
  return (
    <div className="flex items-start justify-between gap-4 rounded-xl border border-emerald-200 bg-emerald-50 p-4">
      <div className="flex gap-3">
        <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
        <div>
          <p className="text-sm font-semibold text-emerald-800">Saldo awal berhasil disimpan sebagai DRAFT.</p>
          <p className="mt-1 text-sm text-emerald-700">
            Kode transaksi: <span className="font-medium">{result.transactionCode}</span>. Posting dilakukan terpisah melalui Jurnal Umum.
          </p>
        </div>
      </div>
      <button type="button" onClick={onClose} className="rounded-md p-1 text-emerald-700 hover:bg-emerald-100">
        <X className="h-4 w-4" />
      </button>
    </div>
  );
}
