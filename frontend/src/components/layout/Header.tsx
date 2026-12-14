import { useState } from 'react'
import { useAuth } from '@/features/auth/authContext'
import { Bell, Menu, MessageSquare, Sun } from 'lucide-react'

interface HeaderProps {
  title: string
  subtitle?: string
  onToggleLeft: () => void
  onToggleRight?: () => void
  rightOpen?: boolean
}

export const Header = ({ title, subtitle, onToggleLeft, onToggleRight, rightOpen = false }: HeaderProps) => {
  const { user, signOut } = useAuth()
  const [error, setError] = useState('')
  const [showNotifications, setShowNotifications] = useState(false)
  const initial = user?.name.trim().charAt(0).toUpperCase() || 'U'
  return (
  <header className="relative z-20 flex h-[86px] shrink-0 items-center border-b border-[#e6eaf2] bg-[#fcfdff] shadow-[0_2px_8px_#26365a05]">
    <div className="hidden h-full w-64 shrink-0 items-center gap-3 border-r border-[#e6eaf2] px-7 lg:flex">
      <div className="flex h-9 w-9 shrink-0 items-end gap-[3px]" aria-hidden="true">
        <span className="h-3.5 w-2.5 rounded-t-sm bg-gradient-to-t from-sky-400 to-sky-500" />
        <span className="h-6 w-2.5 rounded-t-sm bg-gradient-to-t from-sky-400 to-blue-500" />
        <span className="h-8 w-2.5 rounded-t-sm bg-gradient-to-t from-sky-400 to-blue-600" />
      </div>
      <div><span className="text-[23px] font-bold tracking-tight text-[#10152f]">SIA</span><p className="text-xs text-[#394364]">Sistem Akuntansi</p></div>
    </div>
    <button onClick={onToggleLeft} aria-label="Buka menu navigasi" className="ml-2 grid size-11 shrink-0 place-items-center rounded-xl text-[#485474] hover:bg-blue-50 lg:hidden"><Menu size={22} /></button>
    <div className="min-w-0 flex-1 px-3 sm:px-7">
      <h1 className="truncate text-lg font-bold tracking-tight text-[#10152f] sm:text-[24px]">{title}</h1>
      {subtitle && <p className="mt-0.5 hidden truncate text-[13px] text-[#64708b] sm:block">{subtitle}</p>}
    </div>
    <div className="flex shrink-0 items-center gap-1 pr-3 sm:gap-3 sm:pr-7">
      <span title="Tema terang" className="hidden size-10 place-items-center text-[#303b59] sm:grid"><Sun size={23} /></span>
      {onToggleRight && <button onClick={onToggleRight} aria-label={rightOpen ? 'Tutup riwayat chat' : 'Buka riwayat chat'} aria-expanded={rightOpen} aria-controls="ai-history-dialog" className="grid size-10 place-items-center rounded-full text-[#303b59] hover:bg-blue-50 min-[1137px]:hidden"><MessageSquare size={21} /></button>}
      <div className="relative">
        <button type="button" aria-label="Tampilkan notifikasi" aria-expanded={showNotifications} onClick={() => setShowNotifications(value => !value)} className="relative grid size-10 place-items-center rounded-full text-[#303b59] hover:bg-blue-50"><Bell size={23} /></button>
        {showNotifications && <div role="status" className="absolute right-0 top-12 z-50 w-64 rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-600 shadow-xl"><p className="font-bold text-slate-900">Notifikasi</p><p className="mt-1">Belum ada notifikasi baru.</p></div>}
      </div>
      <div className="ml-1 flex items-center gap-3 border-l border-[#e8ecf4] pl-3 sm:ml-2 sm:pl-5">
        <span className="grid size-10 rounded-full border-2 border-indigo-100 bg-indigo-600 place-items-center text-sm font-bold text-white" aria-hidden="true">{initial}</span>
        <div className="hidden min-w-0 sm:block"><p className="max-w-32 truncate text-xs font-semibold text-slate-800">{user?.name}</p><button className="mt-0.5 text-xs text-slate-600 underline hover:text-indigo-700" onClick={() => void signOut().catch(() => setError('Logout gagal. Coba lagi.'))}>Keluar</button></div>
        <button className="text-xs text-slate-600 underline sm:hidden" onClick={() => void signOut().catch(() => setError('Logout gagal. Coba lagi.'))}>Keluar</button>
        {error && <span role="alert" className="text-xs text-red-600">{error}</span>}
      </div>
    </div>
  </header>
)
}
