import { Search } from 'lucide-react';
import { useId } from 'react';

interface Props {
  value: string;
  onChange: (value: string) => void;
}

export function OpeningBalanceSearch({ value, onChange }: Props) {
  const inputId = useId();
  return (
    <label htmlFor={inputId} className="block min-w-0 text-xs font-medium text-slate-600">
      Cari akun
      <span className="relative mt-1.5 block">
        <Search aria-hidden="true" className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
        <input
          id={inputId}
          type="search"
          name="accountSearch"
          value={value}
          onChange={(event) => onChange(event.target.value)}
          placeholder="Kode atau nama akun"
          autoComplete="off"
          className="h-10 w-full rounded-lg border border-slate-200 bg-white pl-9 pr-3 text-sm text-slate-900 outline-none transition placeholder:text-slate-400 focus-visible:border-indigo-500 focus-visible:ring-2 focus-visible:ring-indigo-100"
        />
      </span>
    </label>
  );
}
