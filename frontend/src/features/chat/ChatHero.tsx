import { Sparkles } from 'lucide-react'

export const ChatHero = () => {
  return (
    <div className="max-w-2xl mx-auto w-full text-center mt-4 sm:mt-10">
      <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-indigo-50 border border-indigo-100 text-indigo-700 text-xs font-semibold mb-3">
        <Sparkles className="w-3.5 h-3.5" />
        AI Accounting Assistant Active
      </div>
      <h2 className="text-2xl sm:text-3xl lg:text-4xl font-bold tracking-tight text-gray-900">
        Selamat datang di SIA
      </h2>
      <p className="text-gray-500 text-sm mt-2">
        Ketik instruksi transaksi atau pilih pintasan di bawah ini untuk mencatat jurnal otomatis menggunakan AI.
      </p>
    </div>
  )
}
