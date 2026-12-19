import { isAxiosError } from 'axios';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Modal } from '@/components/ui/Modal';
import { errorMessage } from '@/shared/api/http';
import { csvCell, csvDocument, downloadCsv } from '@/shared/csv';
import { importReferences, previewReferences } from '../api/reference.api';
import type { ColumnMapping, ImportIssue, ImportOptions, ImportPreview, MappingField, ReferenceImportResult } from '../types/reference.types';
import { ReferenceLines } from './ReferenceLines';

const labels: Record<MappingField, string> = {
  journal_code: 'Kode jurnal', description: 'Deskripsi', account_code: 'Kode akun', debit: 'Debit', credit: 'Kredit',
  transaction_date: 'Tanggal transaksi', account_name: 'Nama akun',
};
const fields = Object.keys(labels) as MappingField[];
const fieldClass = 'mt-1 min-h-10 w-full rounded-lg border border-slate-300 bg-white px-2 text-sm';
const primary = 'rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50';

export function ReferenceImportDialog({ onClose, onSuccess }: {
  onClose: () => void; onSuccess: (result: ReferenceImportResult) => void;
}) {
  const [file, setFile] = useState<File>();
  const [step, setStep] = useState(1);
  const [options, setOptions] = useState<ImportOptions>({});
  const [sample, setSample] = useState<ImportPreview>();
  const [review, setReview] = useState<{ preview: ImportPreview; options: ImportOptions }>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const request = useRef<AbortController>(null);
  useEffect(() => () => request.current?.abort(), []);

  function chooseFile(files: FileList | null) {
    const candidate = files?.[0];
    if (!candidate) return;
    setFile(undefined);
    setReview(undefined);
    setSample(undefined);
    setOptions({});
    setStep(1);
    if (files?.length !== 1 || !/\.(csv|xlsx)$/i.test(candidate.name) || candidate.size > 5 * 1024 * 1024) {
      setError('Pilih satu file XLSX atau CSV dengan ukuran maksimal 5 MiB.');
      return;
    }
    setFile(candidate);
    setError('');
  }

  function changeOptions(next: ImportOptions) {
    setReview(undefined);
    setOptions(next);
  }

  function setColumn(key: MappingField, value: string) {
    const mapping: ColumnMapping = { ...options.mapping };
    if (value === '') delete mapping[key];
    else mapping[key] = Number(value);
    changeOptions({ ...options, mapping });
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!file || busy) return;
    const controller = new AbortController();
    request.current = controller;
    setBusy(true);
    setError('');
    try {
      if (step === 3 && review?.preview.fingerprint) {
        const result = await importReferences(file, review.options, review.preview.fingerprint, controller.signal);
        if (!controller.signal.aborted) onSuccess(result);
      } else {
        const finalOptions = step === 2 ? options : { ...options, mapping: undefined };
        const preview = await previewReferences(file, finalOptions, controller.signal);
        if (controller.signal.aborted) return;
        setSample(preview);
        if (step === 2) {
          setReview({ options: finalOptions, preview });
          setStep(3);
        } else {
          setOptions({ ...preview.options, mapping: preview.options.mapping ?? preview.suggestedMapping });
          setStep(2);
        }
      }
    } catch (submitError) {
      if (controller.signal.aborted) return;
      const detail = isAxiosError<{ detail?: { code?: string; preview?: ImportPreview } }>(submitError) ? submitError.response?.data?.detail : undefined;
      if (step === 3) {
        setReview(undefined);
        setStep(2);
        if (detail?.code === 'stale_preview' && detail.preview) {
          setSample((previous) => previous && { ...previous, errors: detail.preview!.errors, warnings: detail.preview!.warnings });
          setError('Data atau pemetaan berubah. Buat preview baru dan tinjau sebelum mengimpor.');
        } else {
          setError(errorMessage(submitError) + ' Buat preview baru untuk memeriksa hasil sebelum mencoba lagi.');
        }
      } else setError(errorMessage(submitError));
    } finally { if (!controller.signal.aborted) setBusy(false); }
  }

  function refreshLayout() {
    setStep(1);
    setSample(undefined);
    setReview(undefined);
  }

  const mappingValues = Object.values(options.mapping ?? {});
  const layoutChanged = sample && (options.sheet !== sample.options.sheet || options.headerRow !== sample.options.headerRow || options.delimiter !== sample.options.delimiter);
  const complete = !layoutChanged && sample?.requiredFields.every((key) => options.mapping?.[key] !== undefined) && new Set(mappingValues).size === mappingValues.length;
  const canImport = !!review?.preview.fingerprint && !review.preview.invalid && !review.preview.conflicts && !review.preview.errors.length;
  const fileIsCsv = file?.name.toLowerCase().endsWith('.csv');

  return <Modal open title="Impor Referensi Jurnal" description={'Langkah ' + step + ' dari 3'} onClose={onClose} dismissible={!busy}>
    <form onSubmit={submit} className="space-y-4 text-sm">
      {error && <p role="alert" className="rounded-lg bg-rose-50 p-3 text-rose-800">{error}</p>}
      {step === 1 && <section className="space-y-3">
        <h3 className="font-semibold">Pilih file</h3>
        <label className="block rounded-lg border border-dashed border-slate-300 bg-slate-50 p-4"
          onDragOver={(event) => event.preventDefault()} onDrop={(event) => { event.preventDefault(); if (!busy) chooseFile(event.dataTransfer.files); }}>
          Tarik file ke sini atau pilih XLSX/CSV
          <input type="file" accept=".xlsx,.csv" disabled={busy} className="mt-2 block w-full" onChange={(event) => chooseFile(event.target.files)} />
        </label>
        {file && <p className="break-all text-slate-700">{file.name} · {Math.ceil(file.size / 1024)} KiB</p>}
        <p className="text-slate-600">Gunakan satu baris per akun. Sertakan kode pengelompokan jurnal, deskripsi, kode CoA, debit, dan kredit. Ubah sel gabungan, subtotal, dan formula menjadi baris data biasa.</p>
        <button type="button" className="text-indigo-700 underline" onClick={() => downloadCsv(csvDocument([
          ['Voucher No', 'Memo', 'GL Code', 'DR', 'CR', 'Date'].map(csvCell),
          ['EX-001', 'Listrik', '6001', '125000', '', '2026-10-10'].map(csvCell),
          ['EX-001', '', '1001', '', '125000', ''].map(csvCell),
        ]), 'contoh-referensi.csv')}>Unduh contoh CSV</button>
      </section>}
      {step <= 2 && file && (step === 2 || options.headerRow !== undefined) && <fieldset disabled={busy} className="grid gap-3 rounded-lg border border-slate-200 p-3 sm:grid-cols-2">
        <legend className="px-1 font-semibold">Format file</legend>
        {!fileIsCsv && <label>Worksheet<select className={fieldClass} value={options.sheet ?? ''} onChange={(event) => changeOptions({ ...options, sheet: event.target.value || null })}>
          <option value="">Otomatis</option>{[...new Set([...(sample?.sheets ?? []), ...(options.sheet ? [options.sheet] : [])])].map((sheet) => <option key={sheet}>{sheet}</option>)}
        </select></label>}
        <label>Baris header<input className={fieldClass} type="number" min={1} max={10001} placeholder="Otomatis" value={options.headerRow ?? ''}
          onChange={(event) => changeOptions({ ...options, headerRow: Number(event.target.value) || null })} /></label>
        {fileIsCsv && <label>Pemisah<select className={fieldClass} value={options.delimiter ?? ''} onChange={(event) => changeOptions({ ...options, delimiter: (event.target.value || null) as ImportOptions['delimiter'] })}>
          <option value="">Otomatis</option><option value=",">Koma</option><option value=";">Titik koma</option>
        </select></label>}
        <label>Format nominal<select className={fieldClass} value={options.numberFormat ?? 'auto'} onChange={(event) => changeOptions({ ...options, numberFormat: event.target.value as ImportOptions['numberFormat'] })}>
          <option value="auto">Otomatis</option><option>id-ID</option><option>en-US</option>
        </select></label>
        <label>Format tanggal<select className={fieldClass} value={options.dateFormat ?? 'auto'} onChange={(event) => changeOptions({ ...options, dateFormat: event.target.value as ImportOptions['dateFormat'] })}>
          <option value="auto">Otomatis</option><option>ISO</option><option>DMY</option><option>MDY</option>
        </select></label>
        {step === 2 && <button type="button" className="self-end text-left text-indigo-700 underline" onClick={refreshLayout}>Muat ulang kolom dari format pilihan</button>}
      </fieldset>}
      {step === 2 && sample && <section className="space-y-3">
        <h3 className="font-semibold">Pemetaan kolom</h3>
        <Issues title="Masalah preview" issues={sample.errors} />
        <Issues title="Peringatan" issues={sample.warnings} />
        {layoutChanged && <p role="status" className="text-amber-900">Muat ulang kolom untuk format file yang baru dipilih.</p>}
        {sample.headers.length ? <>
          <div className="grid gap-3 sm:grid-cols-2">{fields.map((key) => <label key={key}>{labels[key]}{sample.requiredFields.includes(key) ? ' *' : ''}
            <select className={fieldClass} disabled={busy} value={options.mapping?.[key] ?? ''} onChange={(event) => setColumn(key, event.target.value)}>
              <option value="">Pilih kolom</option>
              {sample.headers.map((header, index) => <option disabled={mappingValues.includes(index) && options.mapping?.[key] !== index} key={index} value={index}>{index + 1}. {header || 'Kolom tanpa nama'}</option>)}
            </select>
          </label>)}</div>
          <div className="overflow-x-auto rounded-lg border border-slate-200"><table className="min-w-full text-left">
            <caption className="sr-only">Sampel kolom dari file</caption>
            <thead className="bg-slate-50"><tr>{sample.headers.map((header, index) => <th scope="col" className="whitespace-nowrap p-2" key={index}>{index + 1}. {header}</th>)}</tr></thead>
            <tbody>{sample.sampleRows.map((row, rowIndex) => <tr key={rowIndex}>{sample.headers.map((_, index) => <td className="p-2" key={index}>{row[index]}</td>)}</tr>)}</tbody>
          </table></div>
        </> : <p className="text-slate-600">Periksa worksheet, baris header, dan pemisah. Muat ulang kolom setelah memperbaiki format.</p>}
      </section>}
      {step === 3 && review && <section className="space-y-3">
        <h3 className="font-semibold">Tinjau hasil import</h3>
        <p className="rounded-lg border border-slate-200 bg-slate-50 p-3">{review.preview.valid} valid · {review.preview.duplicates} duplikat · {review.preview.inactiveDuplicates} duplikat nonaktif · {review.preview.conflicts} konflik · {review.preview.invalid} tidak valid</p>
        <p className="text-slate-600">Duplikat dilewati dan versi nonaktif tetap nonaktif. Selesaikan konflik sebelum mengimpor.</p>
        <Issues title="Kesalahan" issues={review.preview.errors} />
        <Issues title="Peringatan" issues={review.preview.warnings} />
        {review.preview.examples.map((example) => <article key={example.sourceJournalCode + (example.transactionDate ?? '')} className="space-y-2">
          <h4 className="font-medium">{example.sourceJournalCode} · {example.transactionDate ?? '—'} · {example.description}</h4>
          <ReferenceLines lines={example.lines} />
        </article>)}
      </section>}
      <div className="flex flex-wrap justify-end gap-3">
        <button disabled={busy} type="button" className="rounded-lg border border-slate-300 px-4 py-2" onClick={step === 1 ? onClose : () => { setReview(undefined); setStep(step - 1); }}> {step === 1 ? 'Batal' : 'Kembali'} </button>
        <button type="submit" className={primary} disabled={busy || !file || (step === 2 && !complete) || (step === 3 && !canImport)}>
          {busy ? 'Memproses…' : step === 1 ? 'Baca kolom' : step === 2 ? 'Buat preview' : 'Impor Referensi'}
        </button>
      </div>
    </form>
  </Modal>;
}

function Issues({ title, issues }: { title: string; issues: ImportIssue[] }) {
  if (!issues.length) return null;
  return <div className="max-h-52 overflow-auto rounded-lg border border-amber-200 bg-amber-50 p-3 text-amber-950">
    <p className="font-semibold">{title}</p>
    <ul className="mt-1 list-disc space-y-1 pl-5">{issues.map((issue, index) =>
      <li key={index}>{[issue.row && 'Baris ' + issue.row, issue.group, labels[issue.field as MappingField] ?? issue.field, issue.message].filter(Boolean).join(' · ')}</li>)}</ul>
  </div>;
}
