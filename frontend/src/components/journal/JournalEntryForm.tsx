import { CheckCircle2, CircleAlert, Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { formatRp } from '@/utils/format'

interface JurnalLine {
  akun: string
  desc: string
  debit: number
  kredit: number
}

const AKUN_OPTIONS = [
  '1-1000 Kas',
  '1-1100 Bank BCA',
  '1-3000 Perlengkapan',
  '4-1000 Pendapatan Penjualan',
  '5-1000 HPP',
  '6-1000 Beban Gaji',
  '6-2000 Beban Sewa',
]

const parseNumber = (value: string) => Number(value.replace(/[^0-9]/g, '')) || 0

export const JournalEntryForm = () => {
  const [lines, setLines] = useState<JurnalLine[]>([
    { akun: '1-3000 Perlengkapan', desc: 'Beli perlengkapan kantor', debit: 500_000, kredit: 0 },
    { akun: '1-1000 Kas', desc: '', debit: 0, kredit: 500_000 },
  ])

  const totalDebit = lines.reduce((sum, line) => sum + line.debit, 0)
  const totalKredit = lines.reduce((sum, line) => sum + line.kredit, 0)
  const isBalanced = totalDebit === totalKredit && totalDebit > 0
  const selisih = Math.abs(totalDebit - totalKredit)

  const updateLine = (index: number, patch: Partial<JurnalLine>) => {
    setLines(lines.map((line, i) => (i === index ? { ...line, ...patch } : line)))
  }

  const addLine = () =>
    setLines([...lines, { akun: AKUN_OPTIONS[0], desc: '', debit: 0, kredit: 0 }])

  const removeLine = (index: number) => setLines(lines.filter((_, i) => i !== index))

  return (
    <>
      {/* Info Jurnal */}
      <div className="bg-white rounded-2xl border border-gray-200/70 shadow-xs p-5 grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div>
          <label className="text-[11px] font-semibold text-gray-400 uppercase tracking-wider">
            Tanggal Transaksi
          </label>
          <input
            type="date"
            defaultValue="2026-10-31"
            className="mt-1.5 w-full text-xs font-medium text-gray-800 bg-white border border-gray-200 rounded-xl px-3 py-2.5 shadow-xs focus:outline-none focus:ring-1 focus:ring-indigo-300"
          />
        </div>
        <div>
          <label className="text-[11px] font-semibold text-gray-400 uppercase tracking-wider">
            No. Jurnal (Otomatis)
          </label>
          <input
            type="text"
            readOnly
            value="JE-2026-0231"
            className="mt-1.5 w-full text-xs font-medium text-gray-400 bg-gray-50 border border-gray-200 rounded-xl px-3 py-2.5 cursor-not-allowed"
          />
        </div>
        <div>
          <label className="text-[11px] font-semibold text-gray-400 uppercase tracking-wider">
            Keterangan
          </label>
          <input
            type="text"
            placeholder="Deskripsi singkat transaksi..."
            className="mt-1.5 w-full text-xs font-medium text-gray-800 bg-white border border-gray-200 rounded-xl px-3 py-2.5 shadow-xs focus:outline-none focus:ring-1 focus:ring-indigo-300 placeholder:text-gray-300"
          />
        </div>
      </div>

      {/* Baris Jurnal */}
      <div className="bg-white rounded-2xl border border-gray-200/70 shadow-xs overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[620px] text-left">
            <thead>
              <tr className="text-[10px] uppercase tracking-wider text-gray-400 border-b border-gray-100 bg-gray-50/60">
                <th className="px-3 py-3 font-semibold w-12"></th>
                <th className="px-2 py-3 font-semibold">Akun</th>
                <th className="px-2 py-3 font-semibold w-48">Deskripsi</th>
                <th className="px-2 py-3 font-semibold text-right w-36">Debit</th>
                <th className="px-2 py-3 font-semibold text-right w-36">Kredit</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-50">
              {lines.map((line, index) => (
                <tr key={index} className="text-xs hover:bg-gray-50/40 transition">
                  <td className="px-3 py-2">
                    <button
                      onClick={() => removeLine(index)}
                      aria-label="Hapus baris"
                      title="Hapus baris"
                      className="w-11 h-11 mx-auto grid place-items-center text-gray-300 hover:text-rose-500 rounded-xl transition"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </td>
                  <td className="px-2 py-2 min-w-[200px]">
                    <select
                      value={line.akun}
                      onChange={(e) => updateLine(index, { akun: e.target.value })}
                      className="w-full font-medium text-gray-800 bg-white border border-gray-200 rounded-lg px-2.5 py-2.5 focus:outline-none focus:ring-1 focus:ring-indigo-300"
                    >
                      {AKUN_OPTIONS.map((option) => (
                        <option key={option}>{option}</option>
                      ))}
                    </select>
                  </td>
                  <td className="px-2 py-2 min-w-[180px]">
                    <input
                      type="text"
                      value={line.desc}
                      placeholder="Deskripsi (opsional)"
                      onChange={(e) => updateLine(index, { desc: e.target.value })}
                      className="w-full text-gray-700 bg-white border border-gray-200 rounded-lg px-2.5 py-2.5 focus:outline-none focus:ring-1 focus:ring-indigo-300 placeholder:text-gray-300"
                    />
                  </td>
                  <td className="px-2 py-2">
                    <input
                      type="text"
                      inputMode="numeric"
                      value={line.debit || ''}
                      placeholder="0"
                      onChange={(e) => updateLine(index, { debit: parseNumber(e.target.value) })}
                      className="w-full text-right font-medium text-gray-800 bg-white border border-gray-200 rounded-lg px-2.5 py-2.5 focus:outline-none focus:ring-1 focus:ring-indigo-300 placeholder:text-gray-300"
                    />
                  </td>
                  <td className="px-2 py-2">
                    <input
                      type="text"
                      inputMode="numeric"
                      value={line.kredit || ''}
                      placeholder="0"
                      onChange={(e) => updateLine(index, { kredit: parseNumber(e.target.value) })}
                      className="w-full text-right font-medium text-gray-800 bg-white border border-gray-200 rounded-lg px-2.5 py-2.5 focus:outline-none focus:ring-1 focus:ring-indigo-300 placeholder:text-gray-300"
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Footer: tambah baris + totals */}
        <div className="p-4 border-t border-gray-100 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 flex-wrap">
          <button
            onClick={addLine}
            className="flex items-center justify-center gap-1.5 px-4 py-2.5 rounded-lg border border-dashed border-gray-300 text-xs text-gray-500 hover:text-gray-700 hover:border-gray-400 transition"
          >
            <Plus className="w-3.5 h-3.5" />
            Tambah Baris
          </button>

          <div className="flex items-center justify-end gap-5 text-xs flex-wrap">
            <div>
              <p className="text-[10px] font-semibold text-gray-400 uppercase tracking-wider">Total Debit</p>
              <p className="font-bold text-gray-900 mt-0.5">{formatRp(totalDebit)}</p>
            </div>
            <div>
              <p className="text-[10px] font-semibold text-gray-400 uppercase tracking-wider">Total Kredit</p>
              <p className="font-bold text-gray-900 mt-0.5">{formatRp(totalKredit)}</p>
            </div>
            <div
              className={`flex items-center gap-1.5 px-3 py-2 rounded-xl text-[11px] font-semibold ${
                isBalanced
                  ? 'bg-emerald-50 text-emerald-600 border border-emerald-100'
                  : 'bg-rose-50 text-rose-500 border border-rose-100'
              }`}
            >
              {isBalanced ? (
                <>
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  Seimbang
                </>
              ) : (
                <>
                  <CircleAlert className="w-3.5 h-3.5" />
                  Selisih {formatRp(selisih)}
                </>
              )}
            </div>
          </div>
        </div>
      </div>
    </>
  )
}
