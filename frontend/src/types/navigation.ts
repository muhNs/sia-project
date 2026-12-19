import type { LucideIcon } from 'lucide-react'

export type PageId =
  | 'chat'
  | 'dashboard'
  | 'users'
  | 'branches'
  | 'journal-references'
  | 'coa'
  | 'journals'
  | 'journal-create'
  | 'saldo-awal'
  | 'ai-agent'
  | 'ledger'
  | 'neraca'
  | 'laba-rugi'
  | 'arus-kas'

export interface SubMenuItem {
  id: string
  label: string
  icon: LucideIcon
  href?: string
  badge?: string
  isAi?: boolean
}

export interface MenuItem {
  id: string
  label: string
  icon: LucideIcon
  href?: string
  actionIcon?: LucideIcon
  hasDropdown?: boolean
  children?: SubMenuItem[]
}

export interface NavSectionConfig {
  title: string
  items: MenuItem[]
}

export interface ChatSession {
  id: string
  title: string
  preview: string
  timeGroup: 'today' | 'yesterday' | 'last7days'
  isActive?: boolean
}
