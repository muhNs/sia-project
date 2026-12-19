import { isAxiosError } from 'axios';
import { ArrowLeft, Plus, Save } from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { BatchSummary } from '../components/BatchSummary';
import { TransactionCard } from '../components/TransactionCard';
import { useCreateJournalBatch } from '../hooks/useCreateJournalBatch';
import { useJournalAccountOptions } from '../hooks/useJournalAccountOptions';
import { findDuplicateDraftTransactionIndexes } from '../journal.duplicates';
import type { CreateJournalBatchRequest, DraftJournalInput, JournalDraftPayload } from '../types/journal.types';
import { localToday, validateJournal } from '../journal.validation';

function createEmptyTransaction(): DraftJournalInput {
  return {
    clientId: crypto.randomUUID(),
    transactionCode: '',
    transactionDate: localToday(),
    description: '',
    lines: [
      { clientId: crypto.randomUUID(), accountCode: '', debit: '', credit: '' },
      { clientId: crypto.randomUUID(), accountCode: '', debit: '', credit: '' },
    ],
  };
}

export function CreateJournalPage() {
  const navigate = useNavigate();
  const { accounts, loading: accountsLoading, error: accountsError } = useJournalAccountOptions();
  const mutation = useCreateJournalBatch();
  const submission = useRef<CreateJournalBatchRequest>(null);
  const active = useRef(true);
  useEffect(() => { active.current = true; return () => { active.current = false; }; }, []);
  const [uncertain, setUncertain] = useState(false);
  const [transactions, setTransactions] = useState<DraftJournalInput[]>(() => [createEmptyTransaction()]);
  const [formError, setFormError] = useState('');

  const validations = useMemo(() => transactions.map(transaction => {
    return validateJournal(transaction, accounts);
  }), [transactions, accounts]);
  const duplicateTransactionIndexes = useMemo(
    () => findDuplicateDraftTransactionIndexes(transactions),
    [transactions],
  );
  const allValid = transactions.length <= 100 && accounts.length > 0 && validations.every(validation => validation.isValid);

  function payloadChanged() {
    submission.current = null;
    mutation.clearError();
  }

  function updateTransaction(clientId: string, value: DraftJournalInput) {
    if (mutation.saving || uncertain) return;
    setTransactions(current => current.map(item => item.clientId === clientId ? value : item));
    setFormError('');
    payloadChanged();
  }

  function addTransaction() {
    if (transactions.length >= 100 || mutation.saving || uncertain) return;
    const transaction = createEmptyTransaction();
    setTransactions(current => [...current, transaction]);
    setFormError('');
    payloadChanged();
  }

  function removeTransaction(clientId: string) {
    if (mutation.saving || uncertain) return;
    setTransactions(current => current.filter(item => item.clientId !== clientId));
    setFormError('');
    payloadChanged();
  }

  async function handleSave() {
    if (!allValid || mutation.saving) return;
    const codes = transactions.map(transaction => transaction.transactionCode.trim().toLowerCase()).filter(Boolean);
    if (new Set(codes).size !== codes.length) {
      setFormError('Setiap transaksi dalam satu batch harus mempunyai kode yang berbeda.');
      return;
    }
    const drafts: JournalDraftPayload[] = transactions.map(transaction => ({
      transactionCode: transaction.transactionCode.trim(),
      transactionDate: transaction.transactionDate,
      description: transaction.description.trim(),
      lines: transaction.lines.map(line => ({
        accountCode: line.accountCode,
        debit: line.debit || '0',
        credit: line.credit || '0',
      })),
    }));
    try {
      submission.current ??= { journals: drafts, type: 'GENERAL', source: 'MANUAL', idempotencyKey: crypto.randomUUID() };
      const result = await mutation.save(submission.current);
      if (!active.current) return;
      navigate('/journals', {
        state: { journalNotice: `${result.created} jurnal berhasil disimpan sebagai DRAFT (${result.transactionCodes.join(', ')}).`, cashMappingMissing: result.cashClassificationConfigured === false },
      });
    } catch (error) {
      if (isAxiosError(error) && (!error.response || error.response.status >= 500)) setUncertain(true);
      else setUncertain(false);
    }
  }

  return (
    <section className="w-full rounded-xl border border-[#e6eaf2] bg-white p-4 sm:p-5">
      {uncertain && <p role="status" className="mb-3 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">Hasil penyimpanan belum diketahui. Simpan kembali untuk mengirim batch yang sama dengan kunci percobaan sebelumnya.</p>}
      <div className="mb-5 flex flex-wrap items-center justify-between gap-4 border-b border-[#e9ecf8] pb-5">
        <div className="flex items-center gap-3.5">
          <button type="button" onClick={() => navigate('/journals')} aria-label="Kembali ke daftar jurnal" className="grid size-[42px] shrink-0 place-items-center rounded-lg bg-[#eeebff] text-[#5047ff] hover:bg-[#e5e0ff]"><ArrowLeft size={20} /></button>
          
        </div>
        <span className="rounded-md border border-[#dce2f4] bg-[#f8f9fd] px-2 py-1 text-[10px] font-medium text-[#64708b]">Tersambung ke API jurnal</span>
      </div>

      {(formError || accountsError || mutation.error) && <p role="alert" className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3 py-3 text-xs text-red-700">{formError || accountsError || mutation.error}</p>}
      {!accountsLoading && !accountsError && !accounts.length && <p className="mb-3 text-sm text-amber-800">Belum ada akun aktif. <Link to="/coa" className="underline">Buka CoA</Link></p>}
      {accountsLoading && <p role="status" className="mb-4 rounded-lg bg-blue-50 px-3 py-3 text-xs text-blue-700">Memuat opsi akun aktif…</p>}

      <form onSubmit={event => { event.preventDefault(); void handleSave(); }} className="text-xs text-[#172033]">
        <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_275px]">
          <div className="flex min-w-0 flex-col gap-3">
            {transactions.map((transaction, index) => (
              <TransactionCard
                key={transaction.clientId}
                index={index}
                value={transaction}
                accounts={accounts}
                validation={validations[index]}
                canRemoveTransaction={transactions.length > 1}
                allowAutomaticCode
                onChange={value => updateTransaction(transaction.clientId, value)}
                onRemove={() => removeTransaction(transaction.clientId)}
              />
            ))}
            <button type="button" onClick={addTransaction} disabled={mutation.saving || uncertain || transactions.length >= 100} className="inline-flex items-center justify-center gap-2 self-start rounded-lg border border-[#cfd5ee] bg-white px-3 py-2.5 text-xs font-semibold text-[#304cff] hover:bg-blue-50"><Plus size={16} /> Tambah Transaksi</button>
          </div>
          <BatchSummary transactions={transactions} validations={validations} />
        </div>
        {duplicateTransactionIndexes.length > 0 && (
          <p role="alert" className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-3 text-xs text-amber-800">
            Ditemukan jurnal yang sama atau sangat mirip dengan jurnal sebelumnya. Pastikan transaksi ini bukan duplikasi.
          </p>
        )}
        <div className="mt-5 flex flex-wrap justify-end gap-2 border-t border-[#edf0f8] pt-4">
          <button type="button" onClick={() => navigate('/journals')} className="rounded-lg border border-slate-200 bg-white px-5 py-2.5 text-xs font-semibold text-slate-600 hover:bg-slate-50">Batal</button>
          <button type="submit" disabled={!allValid || mutation.saving || accountsLoading} className="inline-flex items-center justify-center gap-2 rounded-lg border border-[#4058ed] bg-[linear-gradient(#536cff,#3652ee)] px-4 py-2.5 text-xs font-semibold text-white shadow-sm hover:brightness-95 disabled:cursor-not-allowed disabled:opacity-40"><Save size={15} /> {mutation.saving ? 'Menyimpan…' : 'Simpan sebagai Draft'}</button>
        </div>
      </form>
    </section>
  );
}
