import { MoreHorizontal } from 'lucide-react'

interface UserProfileCardProps { name?: string; role?: string }

export const UserProfileCard = ({
  name = 'Emilia Caitlin',
  role = 'Accountant Lead',
}: UserProfileCardProps) => (
  <div className="flex items-center gap-3 rounded-xl border border-[#e5eaf4] bg-white/70 px-3 py-3 shadow-[0_2px_5px_#26365a03]">
    <span className="grid size-10 shrink-0 place-items-center rounded-full border border-indigo-100 bg-indigo-600 text-sm font-bold text-white" aria-hidden="true">{name.trim().charAt(0).toUpperCase()}</span>
    <div className="min-w-0 flex-1">
      <p className="truncate text-[13px] font-bold leading-tight text-[#19213b]">{name}</p>
      <p className="mt-1 truncate text-[11px] text-[#78829c]">{role}</p>
    </div>
    <MoreHorizontal size={18} className="shrink-0 text-[#64708b]" aria-hidden="true" />
  </div>
)
