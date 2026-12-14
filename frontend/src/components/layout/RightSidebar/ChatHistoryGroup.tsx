import type { ChatSession } from '@/types/navigation'
import { ChatHistoryItem } from './ChatHistoryItem'

interface ChatHistoryGroupProps {
  title: string
  items: ChatSession[]
  onSelectChat?: (chatId: string) => void
}

export const ChatHistoryGroup = ({
  title,
  items,
  onSelectChat,
}: ChatHistoryGroupProps) => {
  if (items.length === 0) return null

  return (
    <div>
      <p className="text-[10px] font-bold text-gray-400 uppercase tracking-wider px-1 mb-2">
        {title}
      </p>
      <div className="space-y-1.5">
        {items.map((chat) => (
          <ChatHistoryItem
            key={chat.id}
            chat={chat}
            onSelect={onSelectChat}
          />
        ))}
      </div>
    </div>
  )
}
