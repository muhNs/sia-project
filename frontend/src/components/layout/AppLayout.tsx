import { useAuth } from '@/features/auth/authContext'
import { BranchScopeProvider } from '@/features/branches/components/BranchScopeProvider'
import { BranchSelector } from '@/features/branches/components/BranchSelector'
import { useEffect, useState } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import { Header } from './Header'
import { LeftSidebar } from './LeftSidebar/LeftSidebar'
import { PAGE_META, getPageIdByPath, oneBranchPages, scopePages } from '@/constants/navigation'


export function AppLayout() {
  const { user } = useAuth()
  return <BranchScopeProvider key={user?.id + ':' + (user?.branchId ?? '')}><AccountingLayout /></BranchScopeProvider>
}

const AccountingLayout = () => {
  const { user } = useAuth()
  const location = useLocation()
  const [leftKey, setLeftKey] = useState<string | null>(null)
  const [rightKey, setRightKey] = useState<string | null>(null)
  const leftOpen = leftKey === location.key
  const rightOpen = rightKey === location.key
  const isAgent = location.pathname === '/ai-agent'
  const pageId = getPageIdByPath(location.pathname)
  const meta = PAGE_META[pageId]
  const title = pageId === 'branches' && user?.role === 'ACCOUNTANT' ? 'Cabang Saya' : meta.title
  const close = () => { setLeftKey(null); setRightKey(null) }
  useEffect(() => {
    if (!leftOpen) return
    function dismiss(event: KeyboardEvent) {
      if (event.key !== 'Escape') return
      setLeftKey(null)
      document.getElementById('navigation-toggle')?.focus()
    }
    document.addEventListener('keydown', dismiss)
    return () => document.removeEventListener('keydown', dismiss)
  }, [leftOpen])
  const isCard = ['/coa', '/journals', '/journals/create'].includes(location.pathname)
  const outlet = <Outlet context={{ aiHistoryOpen: rightOpen, closeAiHistory: () => setRightKey(null) }} />
  return <div className="flex h-dvh w-full flex-col overflow-hidden bg-[#F8F9FA] text-[#1E2024] antialiased">
    <a href="#app-content" className="fixed left-3 top-3 z-[100] -translate-y-24 rounded-lg bg-white px-4 py-2 text-sm font-bold text-indigo-700 shadow-lg transition focus:translate-y-0">Lewati ke konten utama</a>
    <Header leftOpen={leftOpen} title={title} scope={(scopePages.includes(pageId) || (user?.role === 'ACCOUNTANT' && (isAgent || pageId === 'journal-create'))) && <BranchSelector required={oneBranchPages.includes(pageId)} />} onToggleLeft={() => setLeftKey(current => current === location.key ? null : location.key)} onToggleRight={isAgent ? () => setRightKey(current => current === location.key ? null : location.key) : undefined} rightOpen={rightOpen} />
    <div className="relative flex min-h-0 flex-1 overflow-hidden">
      {leftOpen && <button aria-label="Tutup navigasi" className="fixed inset-0 z-30 bg-black/30 lg:hidden" onClick={close} />}
      <LeftSidebar open={leftOpen} onClose={close} />
      {isCard ? <main id="app-content" tabIndex={-1} className="min-w-0 flex-1 overflow-auto p-4 text-xs text-[#101331] outline-none sm:px-7 sm:py-[22px]">{outlet}</main> : <div id="app-content" tabIndex={-1} className="contents outline-none">{outlet}</div>}
    </div>
  </div>
}
