import { useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { ChevronDown } from 'lucide-react'
import { PAGE_ROUTES } from '@/constants/navigation'
import type { MenuItem, PageId } from '@/types/navigation'

interface NavItemProps { item: MenuItem }
const itemStyle = (active: boolean) => `flex w-full items-center justify-between gap-2 rounded-[10px] px-3 py-3 text-[13px] transition-colors focus-visible:outline-2 focus-visible:outline-blue-500 ${active ? 'bg-gradient-to-r from-[#eaf2ff] to-[#dbe8ff] font-semibold text-[#0655ff]' : 'font-medium text-[#303b59] hover:bg-[#f0f4fb]'}`

export const NavItem = ({ item }: NavItemProps) => {
  const { pathname } = useLocation()
  const isChildActive = item.children?.some(child => PAGE_ROUTES[child.id as PageId] === pathname) ?? false
  const [expanded, setExpanded] = useState<boolean | null>(null)
  const isOpen = expanded ?? isChildActive
  const Icon = item.icon
  const isActive = PAGE_ROUTES[item.id as PageId] === pathname || (item.id === 'journals' && pathname === PAGE_ROUTES['journal-create'])

  if (item.hasDropdown && item.children) return (
    <div>
      <button type="button" onClick={() => setExpanded(!isOpen)} aria-expanded={isOpen} className={itemStyle(isChildActive)}>
        <span className="flex items-center gap-3"><Icon className="size-5 shrink-0" /><span>{item.label}</span></span>
        <ChevronDown className={`size-4 shrink-0 transition-transform ${isOpen ? 'rotate-180' : ''}`} />
      </button>
      {isOpen && <div className="mt-1 ml-5 space-y-1 border-l border-[#e1e7f2] pl-2">
        {item.children.map(child => {
          const ChildIcon = child.icon
          const active = PAGE_ROUTES[child.id as PageId] === pathname
          return <Link key={child.id} to={PAGE_ROUTES[child.id as PageId]} aria-current={active ? 'page' : undefined} className={itemStyle(active)}><span className="flex items-center gap-2"><ChildIcon className="size-4 shrink-0" />{child.label}</span>{child.badge && <span className="rounded-full bg-blue-600 px-1.5 text-[10px] text-white">{child.badge}</span>}</Link>
        })}
      </div>}
    </div>
  )

  return <Link to={PAGE_ROUTES[item.id as PageId]} aria-current={isActive ? 'page' : undefined} className={itemStyle(isActive)}>
    <span className="flex items-center gap-3"><Icon className="size-5 shrink-0" /><span>{item.label}</span></span>
  </Link>
}
