import { useNavigate } from 'react-router-dom'
import type { PageId } from '@/types/navigation'
import { PAGE_ROUTES } from '@/constants/navigation'
import { ChatHero } from './ChatHero'
import { ChatInput } from './ChatInput'
import { QuickActions } from './QuickActions'

// Pintasan → halaman tujuan
const ACTION_ROUTES: Record<string, PageId> = {
  'ai-journal': 'ai-agent',
  'receipt-ocr': 'ai-agent',
  'check-balance': 'neraca',
  'ask-coa': 'coa',
}

export const ChatMain = () => {
  const navigate = useNavigate()

  const handleActionClick = (actionId: string) => {
    const pageId = ACTION_ROUTES[actionId]
    if (pageId) navigate(PAGE_ROUTES[pageId])
  }

  return (
    <main className="flex-1 p-3 sm:p-6 flex flex-col justify-between overflow-y-auto min-w-0">
      <div className="bg-white rounded-2xl sm:rounded-3xl border border-gray-200/70 shadow-sm flex-1 flex flex-col justify-between p-4 sm:p-8 relative">
        <div>
          <ChatHero />
          <QuickActions onActionClick={handleActionClick} />
        </div>
        <ChatInput onSend={(message) => navigate('/ai-agent', { state: { initialMessage: message } })} />
      </div>
    </main>
  )
}
