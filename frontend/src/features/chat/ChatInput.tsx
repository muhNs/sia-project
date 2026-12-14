import { useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'
import { Mic, Paperclip, Send } from 'lucide-react'

interface ChatInputProps {
  /** Controlled mode (opsional) — dipakai parent untuk mengisi/menghapus nilai */
  value?: string
  onValueChange?: (value: string) => void
  onSend?: (message: string) => void
  onAttach?: () => void
  onVoice?: () => void
}

export const ChatInput = ({ value, onValueChange, onSend, onAttach, onVoice }: ChatInputProps) => {
  const [internalValue, setInternalValue] = useState('')
  const inputValue = value ?? internalValue

  const setValue = (next: string) => {
    if (onValueChange) onValueChange(next)
    else setInternalValue(next)
  }

  const handleSend = () => {
    if (!inputValue.trim()) return
    onSend?.(inputValue)
    setValue('')
  }

  const handleKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Enter' && event.nativeEvent.isComposing) event.preventDefault()
  }

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    handleSend()
  }

  return (
    <div className="max-w-2xl mx-auto w-full mt-6 sm:mt-10">
      <form onSubmit={handleSubmit} className="border border-gray-200 rounded-2xl p-3 bg-white shadow-sm focus-within:ring-2 focus-within:ring-indigo-500/20 focus-within:border-indigo-400 transition">
        <div className="flex items-center justify-between px-1 pt-1 gap-2">
          <label htmlFor="global-chat-input" className="sr-only">Instruksi transaksi</label>
          <input
            id="global-chat-input"
            name="message"
            type="text"
            value={inputValue}
            onChange={(e) => setValue(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Contoh: Beli perlengkapan kantor senilai 500rb tunai..."
            className="w-full text-sm text-gray-800 focus:outline-none bg-transparent min-w-0"
          />
          <button
            type="submit"
            aria-label="Kirim"
            className="w-10 h-10 shrink-0 grid place-items-center text-gray-500 hover:text-black rounded-full transition cursor-pointer"
          >
            <Send className="w-4 h-4" />
          </button>
        </div>

        <div className="flex items-center justify-between pt-4 mt-2 border-t border-gray-100 text-xs text-gray-500 gap-3 flex-wrap">
          <div className="flex items-center gap-4">
            {onAttach && <button
              type="button"
              onClick={onAttach}
              className="flex items-center gap-1.5 hover:text-gray-800 transition cursor-pointer py-1"
            >
              <Paperclip className="w-3.5 h-3.5" />
              <span>Lampirkan Struk</span>
            </button>}
            {onVoice && <button
              type="button"
              onClick={onVoice}
              className="flex items-center gap-1.5 hover:text-gray-800 transition cursor-pointer py-1"
            >
              <Mic className="w-3.5 h-3.5" />
              <span>Pesan Suara</span>
            </button>}
          </div>
          <span className="text-[11px] text-gray-400">Siap mencatat</span>
        </div>
      </form>

      <p className="text-[11px] text-center text-gray-400 mt-3">
        Asisten AI memetakan debit/kredit otomatis sesuai CoA Anda. Verifikasi kembali sebelum finalisasi.
      </p>
    </div>
  )
}
