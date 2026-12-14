# API Laporan Laba Rugi dan Neraca

| Metode dan path | Parameter wajib |
| --- | --- |
| `GET /api/v1/reports/profit-loss` | `dateFrom`, `dateTo` |
| `GET /api/v1/reports/balance-sheet` | `asOf` |

Kedua endpoint memakai cookie akses aplikasi dan menerima peran `ACCOUNTANT` serta `ADMIN`, sesuai izin baca Buku Besar. Skema respons terdaftar di `/openapi.json`. Parameter memakai tanggal kalender `YYYY-MM-DD`. Laba Rugi mencakup tanggal awal dan akhir, sedangkan Neraca mencakup seluruh tanggal sampai dengan `asOf`.

Atur `BUSINESS_NAME` di `.env` untuk identitas `entity`. Jika variabel belum diatur, API memakai `APP_NAME`. Mata uang laporan adalah `IDR`.

| HTTP | Kondisi | Penanganan di frontend |
| --- | --- | --- |
| `200` | Laporan berhasil. Periode kosong mengembalikan daftar kosong dan total `"0.00"`. | Render hasil. Tampilkan keadaan kosong jika `journalCount === 0`. |
| `401` | Cookie akses hilang, tidak valid, atau sesi kedaluwarsa. | Gunakan alur login jika pembaruan sesi gagal. |
| `403` | Peran pengguna tidak memiliki izin. | Tampilkan pesan izin dari API. |
| `409` | Kode akun pada jurnal tidak ditemukan atau kategori utama akun tidak dikenal. | Tampilkan pesan `detail` agar konflik data dapat diperiksa. |
| `422` | Parameter hilang, tanggal tidak valid, atau `dateFrom` melebihi `dateTo`. | Tampilkan pesan validasi dari `detail[].msg` dan biarkan pengguna memperbaiki filter. |

## Cakupan dan rekonsiliasi

- Sumber laporan adalah detail jurnal `POSTED` pada pembukuan yang sama dengan Buku Besar, termasuk akun yang kini `INACTIVE`. Usulan AI masuk laporan setelah jurnalnya diposting.
- Laba Rugi menghitung `journalCount` dari jurnal unik yang memiliki detail pendapatan atau beban dalam rentang laporan. Neraca menghitung jurnal unik yang memiliki detail sampai tanggal posisi, termasuk jurnal `OPENING` yang berlaku.
- `reportGroup` berasal dari kategori dan nilai `subkategori_akun`. Kode pos seperti `ASET_LANCAR` dan `HPP` dapat digunakan sebagai nilai subkategori. Label yang tercakup dalam pemetaan, seperti `Aset Lancar` dan `Harga Pokok Penjualan`, berlaku juga. Akun dengan subkategori kosong atau di luar pemetaan masuk `BELUM_DIPETAKAN` dan tetap berkontribusi pada total.
- `grossProfit` dan `operatingProfit` bernilai `null` jika tidak ada aktivitas Penjualan Bersih atau HPP, atau ada saldo pendapatan atau beban nonnol yang belum terpetakan. Akun dengan aktivitas dan saldo neto nol tetap muncul dalam rincian.
- Rekonsiliasi memakai debit dikurangi kredit di Buku Besar, termasuk saldo awal dan mutasi untuk posisi kumulatif. Balik tanda neto tersebut untuk mencocokkan saldo penyajian liabilitas, ekuitas, dan pendapatan.
- `recordedEquity` dan baris `equity` memuat saldo akun ekuitas CoA. `unclosedEarnings` memuat sisa pendapatan dikurangi beban kumulatif dan sudah ditambahkan satu kali dalam `totalEquity`.

Model jurnal saat ini menyediakan `GENERAL` dan `OPENING`. Penyesuaian, penutupan, atau pembalik yang diposting sebagai `GENERAL` mengikuti tanggal dan kategori akun sebagaimana mutasi biasa. Laba Rugi dapat berubah jika periode yang dipilih mencakup penutupan manual atau pembalik penutupan. Neraca tetap menghitung pemindahan saldo tersebut pada tanggal efektifnya. Untuk data migrasi, cocokkan saldo jurnal pembuka dengan saldo penutup sistem lama dan periksa apakah mutasi yang sudah diringkas juga diimpor sebagai jurnal terpisah.

## Contoh respons aktual

Contoh berikut berasal dari pengujian HTTP dengan saldo awal 31 Oktober dan satu penjualan pada 1 November 2026.

### Laba Rugi

`GET /api/v1/reports/profit-loss?dateFrom=2026-11-01&dateTo=2026-11-30`

```json
{
  "entity": "Perusahaan Contoh",
  "currency": "IDR",
  "journalCount": 1,
  "subtotals": [
    {"category": "REVENUE", "reportGroup": "PENJUALAN_BERSIH", "amount": "100000.00"},
    {"category": "EXPENSE", "reportGroup": "HPP", "amount": "60000.00"}
  ],
  "dateFrom": "2026-11-01",
  "dateTo": "2026-11-30",
  "revenue": [
    {"accountCode": "4101", "accountName": "Penjualan", "reportGroup": "PENJUALAN_BERSIH", "amount": "100000.00"}
  ],
  "expenses": [
    {"accountCode": "5101", "accountName": "HPP", "reportGroup": "HPP", "amount": "60000.00"}
  ],
  "totalRevenue": "100000.00",
  "totalExpenses": "60000.00",
  "grossProfit": "40000.00",
  "operatingProfit": "40000.00",
  "profit": "40000.00"
}
```

### Neraca

`GET /api/v1/reports/balance-sheet?asOf=2026-11-30`

```json
{
  "entity": "Perusahaan Contoh",
  "currency": "IDR",
  "journalCount": 2,
  "subtotals": [
    {"category": "ASSET", "reportGroup": "ASET_LANCAR", "amount": "100000.00"},
    {"category": "EQUITY", "reportGroup": "MODAL", "amount": "60000.00"}
  ],
  "asOf": "2026-11-30",
  "assets": [
    {"accountCode": "0012", "accountName": "Kas", "reportGroup": "ASET_LANCAR", "amount": "100000.00"},
    {"accountCode": "1201", "accountName": "Persediaan", "reportGroup": "ASET_LANCAR", "amount": "0.00"}
  ],
  "liabilities": [],
  "equity": [
    {"accountCode": "3101", "accountName": "Modal Pemilik", "reportGroup": "MODAL", "amount": "60000.00"}
  ],
  "totalAssets": "100000.00",
  "totalLiabilities": "0.00",
  "recordedEquity": "60000.00",
  "unclosedEarnings": "40000.00",
  "totalEquity": "100000.00",
  "liabilitiesAndEquity": "100000.00",
  "difference": "0.00",
  "isBalanced": true
}
```

## Fetch dari frontend SIA

### Konfigurasi dan autentikasi

Untuk API lokal, gunakan konfigurasi berikut pada `.env` frontend lalu jalankan ulang Vite. Buka frontend di `http://127.0.0.1:5173` agar memakai hostname yang sama dengan API. Origin frontend perlu tercantum di `CORS_ORIGINS` backend.

```dotenv
VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1
VITE_USE_MOCK_API=false
```

Masuk melalui halaman login dengan akun backend. Contoh memakai `publicApi` dari `@/lib/http`, yang mengirim cookie melalui `withCredentials: true`. Pada `401`, klien mencoba memperbarui sesi dan mengulang request sekali jika berhasil. Untuk GET laporan, kirim tanggal melalui `params` dan pakai path relatif karena base URL sudah memuat `/api/v1`. [Dokumentasi autentikasi](API_AUTH.md)

### Adapter TypeScript

Di `src/features/reports/types/report.types.ts`, gunakan tipe baris berikut. `accountId` tetap tersedia untuk data mock, sedangkan baris dari API memakai kode akun sebagai identitas.

```ts
export interface ReportRow {
  accountId?: number
  code: string
  name: string
  amountMinor: number
  reportGroup?: string
}
```

Gunakan contoh berikut di `src/features/reports/api/report.api.ts`. Mapper mempertahankan kode seperti `"0012"`, mengambil total dari backend, dan mengubah nominal bertanda ke satuan seperseratus rupiah. `toMinor` menangani konversi eksak dan memeriksa batas bilangan bulat aman. Tanda dikembalikan setelah konversi, sehingga `"-15000.00"` menjadi `-1500000`.

```ts
import { publicApi } from '@/lib/http'
import { ENTITY_NAME, USE_MOCK_API } from '@/shared/config'
import { readStore } from '@/shared/mock/store'
import { toMinor } from '@/shared/money'
import { calculateBalanceSheet, calculateProfitLoss, validateReportDate } from './reportCalculations'
import type { BalanceSheetReport, ProfitLossReport, ReportRow, ReportSource } from '../types/report.types'

type AccountDto = {
  accountCode: string
  accountName: string
  reportGroup: string
  amount: string
}

type SubtotalDto = {
  category: ReportSource['accounts'][number]['group']
  reportGroup: string
  amount: string
}

type ReportDto = {
  entity: string
  currency: 'IDR'
  journalCount: number
  subtotals: SubtotalDto[]
}

type ProfitLossDto = ReportDto & {
  dateFrom: string
  dateTo: string
  revenue: AccountDto[]
  expenses: AccountDto[]
  totalRevenue: string
  totalExpenses: string
  grossProfit: string | null
  operatingProfit: string | null
  profit: string
}

type BalanceSheetDto = ReportDto & {
  asOf: string
  assets: AccountDto[]
  liabilities: AccountDto[]
  equity: AccountDto[]
  totalAssets: string
  totalLiabilities: string
  recordedEquity: string
  unclosedEarnings: string
  totalEquity: string
  liabilitiesAndEquity: string
  difference: string
  isBalanced: boolean
}

type ReportMetadata = {
  currency?: ReportDto['currency']
  subtotals?: Array<Omit<SubtotalDto, 'amount'> & { amountMinor: number }>
}

type ProfitLossResult = ProfitLossReport & ReportMetadata & {
  grossProfitMinor?: number | null
  operatingProfitMinor?: number | null
}

function signedMinor(amount: string): number {
  return amount.startsWith('-') ? -toMinor(amount.slice(1)) : toMinor(amount)
}

function mapRow(row: AccountDto): ReportRow {
  return {
    code: row.accountCode,
    name: row.accountName,
    reportGroup: row.reportGroup,
    amountMinor: signedMinor(row.amount),
  }
}

function mapMetadata(data: ReportDto) {
  return {
    entity: data.entity,
    currency: data.currency,
    journalCount: data.journalCount,
    subtotals: data.subtotals.map(({ amount, ...group }) => ({
      ...group,
      amountMinor: signedMinor(amount),
    })),
  }
}

export async function getProfitLoss(
  dateFrom: string,
  dateTo: string,
  signal?: AbortSignal,
): Promise<ProfitLossResult> {
  validateReportDate(dateFrom)
  validateReportDate(dateTo)
  if (dateFrom > dateTo) throw new Error('Tanggal mulai tidak boleh melebihi tanggal akhir.')
  if (USE_MOCK_API) return calculateProfitLoss(readStore(), dateFrom, dateTo, ENTITY_NAME)

  const { data } = await publicApi.get<ProfitLossDto>('/reports/profit-loss', {
    params: { dateFrom, dateTo },
    signal,
  })
  return {
    ...mapMetadata(data),
    dateFrom: data.dateFrom,
    dateTo: data.dateTo,
    revenue: data.revenue.map(mapRow),
    expenses: data.expenses.map(mapRow),
    totalRevenueMinor: signedMinor(data.totalRevenue),
    totalExpensesMinor: signedMinor(data.totalExpenses),
    grossProfitMinor: data.grossProfit === null ? null : signedMinor(data.grossProfit),
    operatingProfitMinor: data.operatingProfit === null ? null : signedMinor(data.operatingProfit),
    profitMinor: signedMinor(data.profit),
  }
}

export async function getBalanceSheet(
  asOf: string,
  signal?: AbortSignal,
): Promise<BalanceSheetReport & ReportMetadata> {
  validateReportDate(asOf)
  if (USE_MOCK_API) return calculateBalanceSheet(readStore(), asOf, ENTITY_NAME)

  const { data } = await publicApi.get<BalanceSheetDto>('/reports/balance-sheet', {
    params: { asOf },
    signal,
  })
  return {
    ...mapMetadata(data),
    asOf: data.asOf,
    assets: data.assets.map(mapRow),
    liabilities: data.liabilities.map(mapRow),
    equity: data.equity.map(mapRow),
    totalAssetsMinor: signedMinor(data.totalAssets),
    totalLiabilitiesMinor: signedMinor(data.totalLiabilities),
    recordedEquityMinor: signedMinor(data.recordedEquity),
    unclosedEarningsMinor: signedMinor(data.unclosedEarnings),
    totalEquityMinor: signedMinor(data.totalEquity),
    liabilitiesAndEquityMinor: signedMinor(data.liabilitiesAndEquity),
    differenceMinor: signedMinor(data.difference),
    isBalanced: data.isBalanced,
  }
}
```

### Hubungkan halaman laporan

Halaman `LabaRugi.tsx` dan `Neraca.tsx` saat ini membaca data contoh dari `reportFixture.ts`. Untuk memuat data API, gunakan `useProfitLoss(applied.from, applied.to)` di Laba Rugi dan `useBalanceSheet(applied)` di Neraca. Keduanya tersedia di `src/features/reports/hooks/useReports.ts` dan menerima tanggal yang sudah diterapkan dari toolbar. Hook meneruskan `AbortSignal` ke adapter agar request lama dibatalkan saat filter berubah atau halaman ditutup.

- Gunakan `loading`, `error`, dan `retry` dari hook. `publicApi` mengubah detail kesalahan FastAPI menjadi pesan yang dapat ditampilkan lewat `error`.
- Gunakan `data.entity` serta baris dan total dari respons yang sama untuk tampilan, CSV, dan cetak. Komponen pratinjau saat ini menerima rupiah, sehingga konversi nilai pada batas tampilan, misalnya `{ code: row.code, name: row.name, amount: fromMinor(row.amountMinor) }`. `fromMinor` tersedia di `@/shared/money`.
- Gunakan `row.code` sebagai kunci baris dan pasangan `category` serta `reportGroup` sebagai kunci subtotal. Tampilkan `grossProfitMinor` dan `operatingProfitMinor` jika memiliki nilai, termasuk `0`.
- Pada Neraca, tampilkan `unclosedEarningsMinor` sebagai komponen ekuitas tersendiri. Gunakan `totalEquityMinor`, `liabilitiesAndEquityMinor`, `differenceMinor`, dan `isBalanced` dari respons untuk ringkasan dan status keseimbangan.
