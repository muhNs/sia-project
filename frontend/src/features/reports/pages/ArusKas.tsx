import { CheckCircle2, FileDown } from 'lucide-react'
import type { ReactNode } from 'react'
import { PageShell } from '@/components/layout/PageShell'
import { formatRp } from '@/utils/format'

interface KasRow {
  label: string
  value: number
  reverse?: boolean
}

const SECTIONS: Array<{
  key: string
  label: string
  badge: string
  rows: KasRow[]
  net: number
}> = [
  {
    key: 'operasi',
    label: 'Arus Kas dari Aktivitas Operasi',
    badge: 'Operasi',
    rows: [
      { label: 'Laba Bersih', value: 12_100_000 },
      { label: 'Penyusutan Peralatan Kantor', value: 1_200_000 },
      { label: 'Kenaikan Piutang Usaha', value: -4_200_000, reverse: true },
      { label: 'Kenaikan Perlengkapan Kantor', value: -1_500_000, reverse: true },
      { label: 'Kenaikan Hutang Pajak', value: 1_200_000 },
    ],
    net: 8_800_000,
  },
  {
    key: 'investasi',
    label: 'Arus Kas dari Aktivitas Investasi',
    badge: 'Investasi',
    rows: [
      { label: 'Pembelian Peralatan Kantor', value: -12_000_000, reverse: true },
    ],
    net: -12_000_000,
  },
  {
    key: 'pendanaan',
    label: 'Arus Kas dari Aktivitas Pendanaan',
    badge: 'Pendanaan',
    rows: [
      { label: 'Setoran Modal Pemilik', value: 15_000_000 },
    ],
    net: 15_000_000,
  },
]

const KAS_AWAL = 5_000_000
const KAS_NET = SECTIONS.reduce((s, sec) => s + sec.net, 0)
const KAS_AKHIR = KAS_AWAL + KAS_NET

const Amount = ({ value, reverse }: { value: number; reverse?: boolean }): ReactNode => {
  const isNegative = reverse || value < 0
  return (
    <span className={`font-semibold ${isNegative ? 'text-rose-500' : 'text-emerald-600'}`}>
      {isNegative ? `- ${formatRp(Math.abs(value))}` : formatRp(value)}
    </span>
  )
}

export const ArusKas = () => {
  return (
    <PageShell
      title="Arus Kas"
      subtitle="Periode 1–31 Oktober 2026 — metode tidak langsung"
      action={
        <button className="flex items-center gap-1.5 text-xs font-semibold text-gray-600 hover:text-gray-900 border border-gray-200 bg-white px-3.5 py-2 rounded-xl shadow-xs transition">
          <FileDown className="w-3.5 h-3.5" />
          Export PDF
        </button>
      }
    >
      <div className="max-w-2xl w-full mx-auto space-y-4">
        {SECTIONS.map((section) => (
          <div key={section.key} className="bg-white rounded-2xl border border-gray-200/70 shadow-xs overflow-hidden">
            <div className="px-6 py-3.5 border-b border-gray-100 flex items-center justify-between">
              <h3 className="text-xs font-bold text-gray-800">{section.label}</h3>
              <span className="text-[10px] font-bold uppercase tracking-wider text-gray-400 bg-gray-100 px-2 py-0.5 rounded-full">
                {section.badge}
              </span>
            </div>
            <div className="divide-y divide-gray-50">
              {section.rows.map((row) => (
                <div key={row.label} className="flex items-center justify-between px-6 py-3 text-xs">
                  <span className="text-gray-600">{row.label}</span>
                  <Amount value={row.value} reverse={row.reverse} />
                </div>
              ))}
            </div>
            <div className="flex items-center justify-between px-6 py-3 bg-gray-50/80 border-t border-gray-100 text-xs">
              <span className="font-bold text-gray-700">Kas Bersih dari {section.badge}</span>
              <Amount value={section.net} reverse={section.net < 0} />
            </div>
          </div>
        ))}

        {/* Ringkasan */}
        <div className="bg-white rounded-2xl border border-gray-200/70 shadow-xs divide-y divide-gray-50 overflow-hidden">
          <div className="flex items-center justify-between px-6 py-3.5 text-xs">
            <span className="text-gray-600">Kas & Setara Kas Awal Periode</span>
            <span className="font-bold text-gray-900">{formatRp(KAS_AWAL)}</span>
          </div>
          <div className="flex items-center justify-between px-6 py-3.5 text-xs">
            <span className="text-gray-600">Kenaikan (Penurunan) Kas Bersih</span>
            <span className={`font-bold ${KAS_NET < 0 ? 'text-rose-500' : 'text-emerald-600'}`}>
              {KAS_NET < 0 ? `- ${formatRp(Math.abs(KAS_NET))}` : formatRp(KAS_NET)}
            </span>
          </div>
          <div className="flex items-center justify-between px-6 py-4 bg-indigo-50/60">
            <span className="text-sm font-bold text-indigo-900">Kas & Setara Kas Akhir Periode</span>
            <span className="text-lg font-bold text-indigo-700">{formatRp(KAS_AKHIR)}</span>
          </div>
        </div>

        {/* Match Banner */}
        <div className="flex items-center gap-3 bg-emerald-50 border border-emerald-100 rounded-2xl px-5 py-4">
          <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" />
          <p className="text-xs text-emerald-800">
            Saldo akhir kas ({formatRp(KAS_AKHIR)}) <b>cocok</b> dengan saldo akun Kas pada
            Dashboard per 31 Okt 2026.
          </p>
        </div>
      </div>
    </PageShell>
  )
}
