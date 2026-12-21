import { Upload } from 'lucide-react';
import { useId, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { Modal } from '@/components/ui/Modal';
import { importAccounts } from '../api/coa.api';
import { getAccountImportIssues, validateAccountImportFile } from '../coa.import';
import type { AccountImportIssue, AccountImportResult } from '../types/coa.types';

interface AccountImportModalProps {
  onClose: () => void;
  onSuccess: (result: AccountImportResult) => void;
}

export function AccountImportModal({ onClose, onSuccess }: AccountImportModalProps) {
  const id = useId();
  const fileInput = useRef<HTMLInputElement>(null);
  const errorSummary = useRef<HTMLDivElement>(null);
  const pending = useRef(false);
  const [file, setFile] = useState<File | null>(null);
  const [importing, setImporting] = useState(false);
  const [fileError, setFileError] = useState('');
  const [issues, setIssues] = useState<AccountImportIssue[]>([]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending.current) return;
    const validationError = validateAccountImportFile(file);
    setFileError(validationError);
    if (validationError || !file) {
      fileInput.current?.focus();
      return;
    }

    pending.current = true;
    setImporting(true);
    setIssues([]);
    try {
      const result = await importAccounts(file);
      onSuccess(result);
    } catch (error) {
      setIssues(getAccountImportIssues(error));
      requestAnimationFrame(() => errorSummary.current?.focus());
    } finally {
      pending.current = false;
      setImporting(false);
    }
  }

  return (
    <Modal
      open
      title="Impor Akun"
      description="Tambahkan akun dari CSV atau Excel (.xlsx). Akun yang sudah identik akan dilewati."
      maxWidthClass="sm:max-w-xl"
      dismissible={!importing}
      onClose={() => { if (!pending.current) onClose(); }}
      footer={(
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" onClick={onClose} disabled={importing} className="min-h-12 rounded-lg border border-slate-300 bg-white px-4 text-sm font-semibold text-slate-600 focus-visible:outline-2 focus-visible:outline-indigo-500 disabled:cursor-not-allowed disabled:opacity-40">Batal</button>
          <button type="submit" form={`${id}-form`} disabled={importing} className="inline-flex min-h-12 items-center justify-center gap-2 rounded-lg border border-[#4058ed] bg-[linear-gradient(#536cff,#3652ee)] px-4 text-sm font-semibold text-white focus-visible:outline-2 focus-visible:outline-indigo-500 disabled:cursor-not-allowed disabled:opacity-40">
            <Upload size={16} aria-hidden="true" />{importing ? 'Mengimpor…' : 'Impor Akun'}
          </button>
        </div>
      )}
    >
      <form id={`${id}-form`} aria-label="Unggah file akun" onSubmit={(event) => void handleSubmit(event)}>
        <div id={`${id}-help`} className="mb-4 space-y-2 rounded-lg bg-slate-50 p-4 text-sm leading-6 text-slate-600">
          <a className="text-indigo-700 underline" href={'data:text/csv;charset=utf-8,' + encodeURIComponent('TYPE,KODE,AKUN,REPORT_GROUP,SUBKATEGORI\r\nAset,1700,Peralatan,ASET_TIDAK_LANCAR,\r\nPendapatan,4101,Penjualan,PENJUALAN,\r\n')} download="template-coa.csv">Unduh template CSV</a>
          <p>Kolom wajib <strong>TYPE</strong>, <strong>KODE</strong>, <strong>AKUN</strong>, dan <strong>REPORT_GROUP</strong>. Kolom <strong>SUBKATEGORI</strong> opsional.</p>
          <p>Kategori: Aset, Liabilitas, Ekuitas, Income/Pendapatan, atau Cost/Beban/Biaya. Simpan kode dengan nol awal sebagai teks di Excel. CSV menggunakan UTF-8 dengan pemisah koma atau titik koma.</p>
          <p>Jika ada kesalahan atau konflik data, seluruh impor dibatalkan.</p>
        </div>
        <label htmlFor={`${id}-file`} className="mb-2 block text-sm font-semibold text-slate-700">File akun (wajib)</label>
        <input
          ref={(input) => {
            fileInput.current = input;
            // React's autoFocus runs before a newly mounted dialog is shown.
            // Set the native flag so showModal() focuses this field when it opens.
            if (input) input.autofocus = true;
          }}
          id={`${id}-file`}
          name="file"
          type="file"
          accept=".csv,.xlsx"
          required
          disabled={importing}
          aria-invalid={Boolean(fileError) || undefined}
          aria-describedby={`${id}-help${fileError ? ` ${id}-file-error` : ''}`}
          onChange={(event) => {
            const selectedFile = event.target.files?.[0] ?? null;
            setFile(selectedFile);
            setFileError(selectedFile ? validateAccountImportFile(selectedFile) : '');
            setIssues([]);
          }}
          className="min-h-12 w-full rounded-lg border border-slate-400 bg-white p-2 text-base text-slate-700 file:mr-3 file:rounded-md file:border-0 file:bg-indigo-50 file:px-3 file:py-2 file:text-sm file:font-semibold file:text-indigo-700 focus-visible:outline-2 focus-visible:outline-indigo-500 disabled:opacity-50"
        />
        {fileError && <p id={`${id}-file-error`} role="alert" className="mt-2 text-sm text-red-700">{fileError}</p>}
        {issues.length > 0 && (
          <div ref={errorSummary} tabIndex={-1} role="alert" className="mt-4 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700 focus-visible:outline-2 focus-visible:outline-red-500">
            <p className="font-semibold">Impor gagal. Periksa masalah berikut:</p>
            <ul className="mt-2 list-disc space-y-2 pl-5">
              {issues.map((issue, index) => (
                <li key={index}><strong>{issue.row === null ? 'File' : `Baris ${issue.row}`}, {issue.field}:</strong> {issue.message}</li>
              ))}
            </ul>
          </div>
        )}
        <p role="status" aria-live="polite" className="mt-3 text-sm text-slate-600">
          {importing ? 'Mengimpor… Mohon tunggu hingga proses selesai.' : file ? `File dipilih: ${file.name}` : 'Pilih satu file untuk memulai impor.'}
        </p>
      </form>
    </Modal>
  );
}
