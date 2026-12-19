import { Bot, CornerDownLeft, Send, Sparkles, UserRound } from 'lucide-react';
import {
  useEffect,
  useId,
  useRef,
  type FormEvent,
  type KeyboardEvent,
} from 'react';
import type {
  AgentThreadStatus,
  AgentTransaction,
  AssistantMessage,
} from '../types/aiAssistant.types';

const WELCOME_MESSAGE: AssistantMessage = {
  id: 'welcome',
  role: 'assistant',
  content: 'Tuliskan satu atau beberapa transaksi. Saya akan menyiapkan satu usulan jurnal untuk setiap baris.',
  createdAt: '',
};

const EXAMPLES = [
  {
    label: 'Contoh 3 transaksi',
    value: [
      '1. Beli peralatan kantor Rp4.000.000. Bayar tunai Rp1.000.000, sisanya utang.',
      '2. Tagihan listrik Rp350.000.',
      '3. Terima pendapatan jasa tunai Rp1.250.000.',
    ].join('\n'),
  },
  { label: 'Pendapatan jasa', value: 'Terima pendapatan jasa Rp8.500.000 via Bank BCA.' },
  { label: 'Beban internet', value: 'Bayar internet kantor Rp750.000 via Bank BCA.' },
];

interface AssistantConversationProps {
  messages: AssistantMessage[];
  pendingMessage: string;
  clarification: AgentTransaction | null;
  domainQuestion?: string | null;
  closed?: boolean;
  value: string;
  status: AgentThreadStatus;
  progressMessage?: string;
  accountsReady: boolean;
  hasTransactions: boolean;
  onValueChange: (value: string) => void;
  onSubmit: () => void;
  onExample: (message: string) => void;
  onClarificationOption: (answer: string) => void;
  onReview: () => void;
}

export function AssistantConversation({
  messages,
  pendingMessage,
  clarification,
  domainQuestion,
  closed = false,
  value,
  status,
  progressMessage,
  accountsReady,
  hasTransactions,
  onValueChange,
  onSubmit,
  onExample,
  onClarificationOption,
  onReview,
}: AssistantConversationProps) {
  const headingId = useId();
  const inputId = useId();
  const listRef = useRef<HTMLOListElement>(null);
  const busy = status === 'PROCESSING' || status === 'SAVING' || status === 'EDITING';
  const displayedMessages = messages.length ? messages : [WELCOME_MESSAGE];
  const composerAvailable = !closed;
  const progressLabel = progressMessage || 'Menyiapkan usulan jurnal · Mencocokkan akun CoA';

  useEffect(() => {
    const behavior = window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior });
  }, [messages.length, pendingMessage, clarification?.transactionId]);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!busy && accountsReady && value.trim()) onSubmit();
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    if (!busy && accountsReady && value.trim()) onSubmit();
  }

  return (
    <section className="flex min-h-[32rem] min-w-0 flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm" aria-labelledby={headingId}>
      <header className="border-b border-slate-100 bg-gradient-to-r from-indigo-50 to-sky-50 px-4 py-4">
        <div className="flex items-start gap-3">
          <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-[#4F39F6] text-white shadow-sm" aria-hidden="true">
            <Sparkles size={19} />
          </span>
          <div className="min-w-0">
            <h2 id={headingId} className="text-base font-bold text-[#141A35]">Percakapan transaksi</h2>
            <p className="mt-1 text-sm leading-5 text-[#52617A]">Tulis satu transaksi per baris untuk input batch.</p>
          </div>
        </div>
      </header>

      <ol ref={listRef} className="custom-scrollbar flex-1 space-y-3 overflow-y-auto px-3 py-4 sm:px-4" aria-label="Percakapan dengan asisten">
        {displayedMessages.map((message) => {
          const fromAssistant = message.role === 'assistant';
          return (
            <li key={message.id} className={`flex min-w-0 items-start gap-2.5 ${fromAssistant ? '' : 'flex-row-reverse'}`}>
              <span className={`grid size-8 shrink-0 place-items-center rounded-full ${fromAssistant ? 'bg-indigo-50 text-indigo-600' : 'bg-slate-100 text-slate-600'}`} aria-hidden="true">
                {fromAssistant ? <Bot size={16} /> : <UserRound size={16} />}
              </span>
              <div className={`max-w-[88%] whitespace-pre-line break-words rounded-2xl px-3.5 py-2.5 text-sm leading-6 ${fromAssistant ? 'rounded-tl-md bg-slate-50 text-slate-700' : 'rounded-tr-md bg-indigo-600 text-white'}`}>
                {message.content}
              </div>
            </li>
          );
        })}

        {pendingMessage && (
          <li className="flex min-w-0 flex-row-reverse items-start gap-2.5">
            <span className="grid size-8 shrink-0 place-items-center rounded-full bg-slate-100 text-slate-600" aria-hidden="true"><UserRound size={16} /></span>
            <div className="max-w-[88%] whitespace-pre-line break-words rounded-2xl rounded-tr-md bg-indigo-600 px-3.5 py-2.5 text-sm leading-6 text-white">{pendingMessage}</div>
          </li>
        )}

        {busy && (
          <li className="flex items-center gap-3 text-sm text-slate-600">
            <progress className="ai-loading-spinner" aria-label={progressLabel} />
            <span>{progressLabel}</span>
          </li>
        )}

        {clarification && (
          <li className="ml-10 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">
            <p className="font-bold">Transaksi {clarification.sequence} · {clarification.title}</p>
            <p className="mt-1 leading-6">{clarification.clarification?.question}</p>
            <div className="mt-3 flex flex-wrap gap-2" aria-label={`Pilihan klarifikasi transaksi ${clarification.sequence}`}>
              {clarification.clarification?.options.map((option) => (
                <button
                  key={option}
                  type="button"
                  disabled={busy}
                  onClick={() => onClarificationOption(option)}
                  className="min-h-10 rounded-full border border-amber-300 bg-white px-3 text-xs font-semibold text-slate-700 transition hover:border-indigo-400 hover:text-indigo-700 disabled:opacity-60"
                >
                  {option}
                </button>
              ))}
            </div>
          </li>
        )}
      </ol>

      {domainQuestion && <p className="mx-4 mb-3 whitespace-pre-line rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">{domainQuestion}</p>}

      <div className="border-t border-slate-100 bg-slate-50/70 p-3 sm:p-4">
        {!hasTransactions && !closed && !domainQuestion && (
          <div className="mb-3 flex flex-wrap gap-2" aria-label="Contoh transaksi">
            {EXAMPLES.map((example) => (
              <button
                key={example.label}
                type="button"
                onClick={() => onExample(example.value)}
                className="min-h-10 rounded-full border border-slate-200 bg-white px-3 text-xs font-medium text-slate-600 transition hover:border-indigo-300 hover:text-indigo-700"
              >
                {example.label}
              </button>
            ))}
          </div>
        )}

        {composerAvailable ? (
          <form onSubmit={submit} aria-labelledby={headingId}>
            <label htmlFor={inputId} className="text-sm font-semibold text-slate-800">
              {clarification || domainQuestion ? 'Jawab klarifikasi' : hasTransactions ? 'Revisi usulan' : 'Deskripsi transaksi'}
            </label>
            <p id={`${inputId}-hint`} className="mt-1 text-xs leading-5 text-slate-500">
              {domainQuestion ? 'Jelaskan kaitannya dengan transaksi akuntansi.' : clarification
                ? `Jawaban ini untuk transaksi ${clarification.sequence}.`
                : 'Enter untuk mengirim, Shift+Enter untuk baris baru.'}
            </p>
            <div className="mt-2 flex items-end gap-2 rounded-xl border border-slate-300 bg-white p-2 shadow-sm focus-within:border-indigo-500 focus-within:ring-2 focus-within:ring-indigo-100">
              <textarea
                id={inputId}
                name={clarification ? 'clarification-answer' : 'transaction-description'}
                value={value}
                onChange={(event) => onValueChange(event.target.value)}
                onKeyDown={handleKeyDown}
                aria-describedby={`${inputId}-hint`}
                placeholder={clarification || hasTransactions ? 'Contoh: Ganti pembayaran ke Bank BCA' : 'Contoh: Bayar internet kantor Rp750.000 via Bank BCA'}
                rows={clarification ? 2 : 4}
                maxLength={20000}
                disabled={busy}
                required
                className="min-h-16 min-w-0 flex-1 resize-y bg-transparent px-2 py-1.5 text-base leading-6 text-slate-900 outline-none placeholder:text-slate-400"
              />
              <button
                type="submit"
                disabled={busy || !accountsReady || !value.trim()}
                className="inline-flex min-h-11 shrink-0 items-center justify-center gap-2 rounded-lg bg-[#4F39F6] px-3 text-sm font-bold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-300"
                aria-label="Kirim"
              >
                <Send size={17} aria-hidden="true" />
                <span className="hidden sm:inline">Kirim</span>
              </button>
            </div>
            <p className="mt-2 flex items-center gap-1.5 text-xs text-slate-500">
              <CornerDownLeft size={13} aria-hidden="true" />
              {accountsReady ? 'CoA aktif siap digunakan.' : 'Menunggu Chart of Accounts aktif…'}
            </p>
          </form>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
            <span>{status === 'CANCELLED' ? 'Sesi dibatalkan. Pilih Chat Baru untuk memulai lagi.' : 'Usulan aktif tersedia di panel jurnal.'}</span>
            <button type="button" onClick={onReview} className="min-h-10 rounded-lg border border-indigo-200 bg-white px-3 font-bold text-indigo-700 hover:bg-indigo-50">
              Tinjau usulan
            </button>
          </div>
        )}
      </div>
    </section>
  );
}
