import { MoreHorizontal } from 'lucide-react'
import type { MouseEvent } from 'react'
import type { ChatSession } from '@/types/navigation'

interface ChatHistoryItemProps {
  chat: ChatSession
  onSelect?: (chatId: string) => void
  onOptionClick?: (e: MouseEvent, chatId: string) => void
}

export const ChatHistoryItem = ({
  chat,
  onSelect,
  onOptionClick,
}: ChatHistoryItemProps) => {
  return (
    <div
      className={`flex items-start gap-1 rounded-xl border p-1 transition group relative ${
        chat.isActive
          ? 'bg-white border-blue-200/80 shadow-xs'
          : 'bg-white/70 hover:bg-white border-gray-200/70 hover:border-gray-300'
      }`}
    >
      <button type="button" onClick={() => onSelect?.(chat.id)} className="min-w-0 flex-1 rounded-lg p-1.5 text-left focus-visible:outline-2 focus-visible:outline-indigo-600">
        <span className="block overflow-hidden">
          <span
            className={`text-xs truncate ${
              chat.isActive
                ? 'font-semibold text-blue-700'
                : 'font-medium text-gray-800'
            }`}
          >
            {chat.title}
          </span>
          <p className="text-[11px] text-gray-400 truncate mt-0.5">
            {chat.preview}
          </p>
        </span>
      </button>
        {onOptionClick && <button
          type="button"
          aria-label="Opsi chat"
          onClick={(e) => {
            e.stopPropagation()
            onOptionClick?.(e, chat.id)
          }}
          className="w-9 h-9 -m-1.5 shrink-0 grid place-items-center opacity-0 group-hover:opacity-100 group-focus-within:opacity-100 focus:opacity-100 text-gray-400 hover:text-gray-700 transition rounded"
        >
          <MoreHorizontal className="w-3.5 h-3.5" />
        </button>}
    </div>
  )
}
