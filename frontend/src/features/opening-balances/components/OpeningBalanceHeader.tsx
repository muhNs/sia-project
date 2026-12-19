import { FileSpreadsheet, RotateCcw, Send } from 'lucide-react';
import { useId } from 'react';

interface Props {
  canSubmit: boolean;
  busy: boolean;
  posted: boolean;
  canPost: boolean;
  onPost: () => void;
  onReset: () => void;
  onImport: (file: File) => void;
}

export function OpeningBalanceHeader({ canSubmit, busy, posted, canPost, onPost, onReset, onImport }: Props) {
  const importInputId = useId();

  return (
    <header className="flex flex-wrap items-center justify-between gap-4">

      <div className="flex flex-wrap gap-2">
        <input
          id={importInputId}
          type="file"
          accept=".csv,text/csv"
          disabled={busy || posted}
          className="peer sr-only"
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) onImport(file);
            event.target.value = '';
          }}
        />
        <label
          htmlFor={importInputId}
          className="inline-flex min-h-10 cursor-pointer items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-semibold text-emerald-700 hover:bg-emerald-100 peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-emerald-600 peer-disabled:pointer-events-none peer-disabled:cursor-not-allowed peer-disabled:opacity-40"
        >
          <FileSpreadsheet aria-hidden="true" size={15} />
          Impor CSV dari Excel
        </label>
        <button
          type="button"
          disabled={busy || posted}
          onClick={onReset}
          className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-600 hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600 disabled:cursor-not-allowed disabled:opacity-40"
        >
          <RotateCcw aria-hidden="true" size={15} />
          Reset
        </button>
        <button
          type="submit"
          disabled={!canSubmit || busy || posted}
          className="inline-flex min-h-10 items-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-xs font-semibold text-white hover:bg-blue-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600 disabled:cursor-not-allowed disabled:opacity-40"
        >
          <Send aria-hidden="true" size={15} />
          {busy ? 'Memproses…' : 'Simpan Draft'}
        </button>
        {canPost && <button type="button" disabled={busy} onClick={onPost} className="rounded-lg border border-blue-200 px-4 py-2 text-xs font-semibold text-blue-700 disabled:opacity-50">Posting</button>}
      </div>
    </header>
  );
}
