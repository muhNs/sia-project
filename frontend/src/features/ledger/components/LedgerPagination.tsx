import { ChevronLeft, ChevronRight } from 'lucide-react';
import type { LedgerPagination as LedgerPaginationType } from '../types/ledger.types';

interface LedgerPaginationProps {
  pagination: LedgerPaginationType;
  onPageChange: (page: number) => void;
}

export function LedgerPagination({ pagination, onPageChange }: LedgerPaginationProps) {
  if (pagination.totalPages <= 1) return null;

  return (
    <div className="flex flex-col gap-3 rounded-2xl border border-slate-200 bg-white px-4 py-3 shadow-sm sm:flex-row sm:items-center sm:justify-between">
      <p className="text-sm text-slate-500">
        Halaman <span className="font-medium text-slate-700">{pagination.page}</span> dari{' '}
        <span className="font-medium text-slate-700">{pagination.totalPages}</span> · {pagination.totalItems} transaksi
      </p>

      <div className="flex gap-2">
        <button
          type="button"
          disabled={pagination.page <= 1}
          onClick={() => onPageChange(pagination.page - 1)}
          className="inline-flex h-9 items-center gap-1 rounded-lg border border-slate-200 px-3 text-sm font-medium text-slate-700 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
        >
          <ChevronLeft className="h-4 w-4" /> Sebelumnya
        </button>
        <button
          type="button"
          disabled={pagination.page >= pagination.totalPages}
          onClick={() => onPageChange(pagination.page + 1)}
          className="inline-flex h-9 items-center gap-1 rounded-lg border border-slate-200 px-3 text-sm font-medium text-slate-700 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
        >
          Berikutnya <ChevronRight className="h-4 w-4" />
        </button>
      </div>
    </div>
  );
}
