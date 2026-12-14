interface Props {
  openingDate: string;
  description: string;
  onDateChange: (value: string) => void;
  onDescriptionChange: (value: string) => void;
  readOnly?: boolean;
}

export function OpeningBalanceMetaForm({
  openingDate,
  description,
  onDateChange,
  onDescriptionChange,
  readOnly = false,
}: Props) {
  return (
    <div className="grid gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm md:grid-cols-[220px_1fr]">
      <label className="block">
        <span className="mb-2 block text-sm font-medium text-slate-700">Tanggal Saldo Awal</span>
        <input
          type="date"
          name="openingDate"
          required
          disabled={readOnly}
          value={openingDate}
          onChange={(event) => onDateChange(event.target.value)}
          className="h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-900 outline-none transition focus-visible:border-indigo-500 focus-visible:ring-2 focus-visible:ring-indigo-100 disabled:cursor-not-allowed disabled:bg-slate-100"
        />
      </label>

      <label className="block">
        <span className="mb-2 block text-sm font-medium text-slate-700">Deskripsi</span>
        <input
          type="text"
          name="description"
          required
          maxLength={2000}
          disabled={readOnly}
          value={description}
          onChange={(event) => onDescriptionChange(event.target.value)}
          placeholder="Contoh: Saldo awal per 1 November 2026"
          className="h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-900 outline-none transition placeholder:text-slate-400 focus-visible:border-indigo-500 focus-visible:ring-2 focus-visible:ring-indigo-100 disabled:cursor-not-allowed disabled:bg-slate-100"
        />
      </label>
    </div>
  );
}
