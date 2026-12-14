import { MessageSquare, Plus, Sparkles, X } from 'lucide-react'
import { CHAT_HISTORY_DATA } from '@/constants/navigation'
import { ChatHistoryGroup } from './ChatHistoryGroup'

export interface RightSidebarProps {
  open?: boolean
  onClose?: () => void
  onOpenChat: () => void
}

export const RightSidebar = ({ open = false, onClose, onOpenChat }: RightSidebarProps) => {
  const todayChats = CHAT_HISTORY_DATA.filter((c) => c.timeGroup === 'today')
  const yesterdayChats = CHAT_HISTORY_DATA.filter((c) => c.timeGroup === 'yesterday')
  const last7DaysChats = CHAT_HISTORY_DATA.filter((c) => c.timeGroup === 'last7days')

  return (
    <aside
      className={`fixed xl:static inset-y-0 right-0 z-40 w-72 bg-[#F8F9FA] border-l border-gray-200/80 p-4 shrink-0 flex-col justify-between overflow-hidden xl:flex ${
        open ? 'flex shadow-2xl' : 'hidden xl:shadow-none'
      }`}
    >
      {/* Header & New Chat Button */}
      <div className="shrink-0 mb-3">
        <div className="flex items-center justify-between mb-3 px-1">
          <div className="flex items-center gap-2">
            <MessageSquare className="w-4 h-4 text-gray-700" />
            <span className="text-xs font-bold text-gray-800 tracking-tight">
              Riwayat Chat
            </span>
          </div>
          <div className="flex items-center gap-1">
            <span className="text-[11px] font-medium text-gray-400 bg-gray-100 px-2 py-0.5 rounded-full">
              {CHAT_HISTORY_DATA.length} sesi
            </span>
            <button
              onClick={onClose}
              aria-label="Tutup riwayat chat"
              className="xl:hidden w-9 h-9 grid place-items-center text-gray-500 hover:bg-gray-100 rounded-xl transition"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        <button
          onClick={onOpenChat}
          type="button"
          className="w-full flex items-center justify-center gap-2 py-2.5 px-3 bg-white hover:bg-gray-50 border border-gray-200 rounded-xl text-xs font-semibold text-gray-700 shadow-sm transition group cursor-pointer"
        >
          <Plus className="w-3.5 h-3.5 text-blue-600 transition group-hover:scale-110" />
          <span>Chat Baru</span>
        </button>
      </div>

      {/* History Items (Scrollable) */}
      <div className="flex-1 overflow-y-auto custom-scrollbar space-y-4 pr-1">
        <ChatHistoryGroup title="Hari Ini" items={todayChats} onSelectChat={onOpenChat} />
        <ChatHistoryGroup title="Kemarin" items={yesterdayChats} onSelectChat={onOpenChat} />
        <ChatHistoryGroup title="7 Hari Terakhir" items={last7DaysChats} onSelectChat={onOpenChat} />
      </div>

      {/* Assistant Status */}
      <div className="pt-3 border-t border-gray-200/80 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-2">
          <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
          <span className="text-[11px] font-medium text-gray-500">Asisten AI siap</span>
        </div>
        <span className="w-7 h-7 rounded-full bg-gradient-to-tr from-blue-600 to-indigo-600 flex items-center justify-center shadow-xs" aria-label="Asisten AI SIA versi 1.3" role="img">
          <Sparkles className="w-3.5 h-3.5 text-white" />
        </span>
      </div>
    </aside>
  )
}
