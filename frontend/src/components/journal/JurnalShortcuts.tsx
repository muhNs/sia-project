import { HandCoins, Paperclip, Plus, Repeat, ShoppingCart } from 'lucide-react'

const SHORTCUTS = [
  {
    id: 'receipt',
    label: 'Lampirkan Struk / Invoice',
    prompt: 'Ekstrak invoice ini dan buat jurnalnya',
    icon: Paperclip,
    bgClass: 'bg-emerald-100',
    colorClass: 'text-emerald-600',
  },
  {
    id: 'cash-purchase',
    label: 'Pembelian Tunai',
    prompt: 'Beli perlengkapan kantor Rp 500.000 tunai, catat jurnalnya ya',
    icon: ShoppingCart,
    bgClass: 'bg-indigo-100/80',
    colorClass: 'text-indigo-600',
  },
  {
    id: 'settle',
    label: 'Pelunasan Piutang',
    prompt: 'Pelunasan piutang PT ABC sebesar Rp 12.500.000 via Bank BCA',
    icon: HandCoins,
    bgClass: 'bg-blue-100',
    colorClass: 'text-blue-600',
  },
  {
    id: 'recurring',
    label: 'Pengeluaran Rutin',
    prompt: 'Catat beban sewa kantor Rp 6.000.000 untuk bulan November',
    icon: Repeat,
    bgClass: 'bg-amber-100',
    colorClass: 'text-amber-600',
  },
]

interface JurnalShortcutsProps {
  onPick?: (prompt: string) => void
}

export const JurnalShortcuts = ({ onPick }: JurnalShortcutsProps) => {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5 mt-8 max-w-xl mx-auto text-left">
      {SHORTCUTS.map((item) => {
        const Icon = item.icon
        return (
          <button
            key={item.id}
            type="button"
            onClick={() => onPick?.(item.prompt)}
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
