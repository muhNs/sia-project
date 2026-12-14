import { Bot, HelpCircle, Plus, Receipt, Scale } from 'lucide-react'

const ACTIONS = [
  {
    id: 'ai-journal',
    label: 'Input Jurnal via AI',
    icon: Bot,
    bgClass: 'bg-indigo-100/80',
    colorClass: 'text-indigo-600',
  },
  {
    id: 'receipt-ocr',
    label: 'Ekstrak Kwitansi / Struk',
    icon: Receipt,
    bgClass: 'bg-emerald-100',
    colorClass: 'text-emerald-600',
  },
  {
    id: 'check-balance',
    label: 'Cek Laporan Neraca',
    icon: Scale,
    bgClass: 'bg-amber-100',
    colorClass: 'text-amber-600',
  },
  {
    id: 'ask-coa',
    label: 'Tanya Standar CoA',
    icon: HelpCircle,
    bgClass: 'bg-rose-100',
    colorClass: 'text-rose-500',
  },
]

interface QuickActionsProps {
  onActionClick?: (actionId: string) => void
}

export const QuickActions = ({ onActionClick }: QuickActionsProps) => {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5 mt-8 max-w-xl mx-auto text-left">
      {ACTIONS.map((item) => {
        const Icon = item.icon
        return (
          <button
            key={item.id}
            type="button"
            onClick={() => onActionClick?.(item.id)}
            className="flex items-center justify-between p-3.5 rounded-2xl border border-gray-200/90 hover:border-gray-300 hover:shadow-sm transition bg-white group cursor-pointer"
          >
            <div className="flex items-center gap-3 min-w-0">
              <div
                className={`w-9 h-9 rounded-xl ${item.bgClass} flex items-center justify-center ${item.colorClass} shrink-0`}
              >
                <Icon className="w-4 h-4" />
              </div>
              <span className="text-xs font-semibold text-gray-800 text-left">
                {item.label}
              </span>
            </div>
            <Plus className="w-4 h-4 text-gray-400 group-hover:text-gray-600 shrink-0" />
          </button>
        )
      })}
    </div>
  )
}
