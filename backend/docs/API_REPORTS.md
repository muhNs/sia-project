# Panduan frontend untuk Laba Rugi dan Neraca

Gunakan `subtotals` sebagai daftar grup yang akan ditampilkan. Ambil baris dari daftar kategori yang sesuai dan gunakan nominal dari respons untuk semua subtotal, total, dan indikator laporan. Tujuannya agar layar, CSV, dan PDF menyajikan laporan yang sama.

## Request dan cakupan cabang

| Laporan | Endpoint | Filter tanggal |
| --- | --- | --- |
| Laba Rugi | `GET /api/v1/reports/profit-loss` | `dateFrom`, `dateTo`, keduanya inklusif |
| Neraca | `GET /api/v1/reports/balance-sheet` | `asOf`, posisi kumulatif hingga tanggal tersebut |

Tanggal memakai `YYYY-MM-DD`. ADMIN mengirim `branchId` numerik positif untuk satu cabang. ACCOUNTANT dapat mengosongkan parameter dan memakai cabang sesi, atau mengirim ID cabangnya sendiri. Gunakan `branch.name` dan `branch.code` dari respons pada dokumen dan ekspor. Pertahankan pemisahan request per cabang dan tanggal yang sudah ada di `useReports.ts`.

Gunakan `publicApi` dari `@/lib/http` untuk sesi berbasis cookie. Jika base URL sudah memuat `/api/v1`, panggil path relatif seperti `/reports/profit-loss`. Untuk backend lokal, arahkan `VITE_API_BASE_URL` ke `http://127.0.0.1:8000/api/v1`, set `VITE_USE_MOCK_API=false`, dan pastikan origin frontend tercantum di CORS backend. [Autentikasi dan sesi](API_AUTH.md)

## Kontrak visibilitas

| Kondisi pada respons | Perlakuan di frontend |
| --- | --- |
| Grup ada di `subtotals` | Render grup dan subtotal dari API. Pasangkan dengan baris berdasarkan `category` dan `reportGroup`. |
| Grup absen dari `subtotals` | Lewati judul, subtotal, dan pemisah untuk grup tersebut. |
| Subtotal `"0.00"` | Render sebagai nol. Grup ini tetap relevan karena ada saldo akun nonnol yang saling mengimbangi. |
| Subtotal ada, daftar baris grup kosong | Kondisi ini bisa terjadi jika semua saldo nonnol berasal dari akun nonaktif dan nilai agregatnya nol. Pertahankan judul statis dan subtotal pada grup utama. Format ringkas Laba Rugi melewati grup tambahan jika subtotal nol dan tidak ada rincian yang terlihat. |
| Baris dengan `accountCode: null` | Tampilkan nama dari API, `Saldo Akun Nonaktif`, dan nominal bertanda. Kosongkan kolom kode dan tampilkan baris sebagai teks biasa. |
| `reportGroup: "BELUM_DIPETAKAN"` | Tampilkan dalam kategori asal, misalnya “Belum dipetakan · Beban”. Kode ini bisa muncul pada beberapa kategori dalam satu laporan. |
| `mappingIncomplete: true` | Tampilkan peringatan beserta `unmappedAccountCount`. Angka tersebut menghitung akun bersaldo nonnol dan bisa lebih besar daripada jumlah baris yang terlihat. |

Backend memakai detail jurnal `POSTED` dan `report_group` dari CoA cabang terpilih. Akun bersaldo nol disaring pada backend. Saldo akun nonaktif tetap dihitung dan ditampilkan sebagai satu baris agregat per kategori dan grup jika nilai agregatnya nonnol. `journalCount` Laba Rugi menghitung jurnal unik dengan detail pendapatan atau beban dalam periode. Pada Neraca, hitungan mencakup jurnal dengan detail hingga tanggal posisi, termasuk jurnal saldo awal.

| Laporan | Pemetaan `category` ke daftar akun | Total dan indikator dari API |
| --- | --- | --- |
| Laba Rugi | `REVENUE` → `revenue`, `EXPENSE` → `expenses` | `totalRevenue`, `totalExpenses`, `grossProfit`, `operatingProfit`, `profitBeforeTax`, `profit` |
| Neraca | `ASSET` → `assets`, `LIABILITY` → `liabilities`, `EQUITY` → `equity` | `totalAssets`, `totalLiabilities`, `recordedEquity`, `unclosedEarnings`, `totalEquity`, `liabilitiesAndEquity`, `difference`, `isBalanced` |

Nominal dikirim sebagai string desimal IDR dengan tanda, misalnya `"-15000.25"`. Gunakan `decimalToMinor` yang sudah tersedia untuk konversi eksak ke `bigint` dan formatter laporan yang ada untuk tampilan. Pertahankan `null` pada metrik laba sebagai nilai yang belum tersedia dan tampilkan “—”. Nominal `"0.00"` tetap ditampilkan sebagai nol. Pada Neraca, `unclosedEarnings` bisa ditampilkan sebagai komponen ekuitas karena backend sudah memasukkannya ke `totalEquity`.

## Perubahan di kode frontend

| Lokasi di `src/features/reports` | Perubahan |
| --- | --- |
| `api/report.api.ts`, `types/report.types.ts` | Ubah `AccountDto.accountCode` dan `ReportRow.code` menjadi `string \| null`. Teruskan kode asli, nama, grup dan nominal lewat `mapRow`. Pertahankan kode seperti `"0012"` sebagai string. |
| `reportPresentation.ts` | Kelompokkan rincian menurut kategori dan `reportGroup`. Format Laba Rugi menempatkan subtotal setelah rincian masing-masing grup, Laba Kotor setelah HPP, dan Laba / Rugi Bersih di akhir. Jika ada penghasilan tambahan, subtotal penjualan diberi label Total Penjualan. |
| `pages/LabaRugi.tsx`, `components/ProfitLossDocument.tsx` | Gunakan `totalRevenue` sebagai pembagi kolom “% Pendapatan”. Tampilkan “—” jika pembagi nol atau nominal baris `null`. Opsi persentase berlaku pada layar, PDF, dan CSV. |
| `components/ReportDocument.tsx`, `components/ProfitLossDocument.tsx` | Gunakan kunci stabil untuk baris agregat dan periksa `row.code === null` saat menampilkan kode. Di Neraca, sel kode agregat kosong. Di Laba Rugi, tampilkan nama tanpa elemen kode. Pertahankan perataan nominal dan tanda minus. |
| `reportExport.ts`, `components/ReportToolbar.tsx` | Gunakan `ReportDocumentData` yang sama untuk layar dan CSV, dan DOM laporan yang sama untuk cetak/PDF. `csvTextCell(row.code, true)` sudah menghasilkan sel kosong untuk `null` dan mempertahankan nol di depan kode asli. Ekspor agregat sebagai satu baris. |

### Membentuk grup dan kunci baris

Contoh ini menerima `ReportSubtotal` dan `ReportRow` setelah keduanya dipetakan dari DTO. Hasilnya dapat dipakai dalam `profitLossDocument` dan `balanceSheetDocument` bersama label serta blok total yang sudah ada.

```ts
import type { ReportCategory, ReportRow, ReportSubtotal } from './types/report.types'

type RowsByCategory = Partial<Record<ReportCategory, readonly ReportRow[]>>

export function groupReportRows(
  subtotals: readonly ReportSubtotal[],
  rowsByCategory: RowsByCategory,
) {
  return subtotals.map((subtotal) => {
    const { category, reportGroup } = subtotal
    const rows = rowsByCategory[category] ?? []
    return {
      key: `${category}:${reportGroup}`,
      rows: rows.filter((row) => row.reportGroup === reportGroup),
      subtotal,
    }
  })
}

export function reportRowKey(sectionKey: string, row: ReportRow): string {
  return row.code === null
    ? `${sectionKey}:inactive`
    : `${sectionKey}:account:${row.code}`
}
```

Untuk Laba Rugi, isi `rowsByCategory` dengan `{ REVENUE: data.revenue, EXPENSE: data.expenses }`. Untuk Neraca, isi dengan `{ ASSET: data.assets, LIABILITY: data.liabilities, EQUITY: data.equity }`. Frontend memakai nominal dari API. `operatingProfit` dan `profitBeforeTax` tetap tersedia untuk integrasi API.

`subtotals: []` adalah respons API yang sah. Saat membedakan hasil API dan mode mock lama, cek keberadaan field (`data.subtotals !== undefined`). Jika fixture mock masih diperlukan untuk menguji tampilan terkini, tambahkan `subtotals` dan baris agregat pada fixture.

## Keadaan layar

| Kondisi | Tampilan |
| --- | --- |
| Request sedang berjalan | Tampilkan keadaan memuat untuk filter yang diterapkan. |
| `journalCount === 0` | Tampilkan pesan belum ada data pada periode atau tanggal posisi yang dipilih. |
| `journalCount > 0` dan `subtotals: []` | Tampilkan total dan status laporan. Jika diperlukan, beri pesan “Tidak ada rincian akun dengan saldo nonnol.” |
| `409` | Tampilkan `detail` dari API, misalnya konflik kategori, grup, atau data jurnal. |
| `401`, `403`, `404`, atau `422` | Pakai penanganan yang ada untuk sesi, izin, cabang tidak ditemukan, atau validasi filter. |

## Contoh respons Laba Rugi

`GET /api/v1/reports/profit-loss?branchId=1&dateFrom=2026-11-01&dateTo=2026-11-30`

Fixture ini memuat akun HPP yang dinonaktifkan setelah jurnalnya diposting. Sebelum pembaruan, detail akun `5101` dan grup kosong ikut dikirim. Respons sekarang berisi dua grup dengan laba bersih tetap `40000.00`.

```json
{
  "entity": "Perusahaan Contoh",
  "branch": {"id": 1, "code": "TEST", "name": "Test Branch"},
  "currency": "IDR",
  "journalCount": 1,
  "subtotals": [
    {"category": "REVENUE", "reportGroup": "PENJUALAN", "amount": "100000.00"},
    {"category": "EXPENSE", "reportGroup": "HPP", "amount": "60000.00"}
  ],
  "mappingIncomplete": false,
  "unmappedAccountCount": 0,
  "dateFrom": "2026-11-01",
  "dateTo": "2026-11-30",
  "revenue": [
    {"accountCode": "4101", "accountName": "Penjualan", "reportGroup": "PENJUALAN", "amount": "100000.00"}
  ],
  "expenses": [
    {"accountCode": null, "accountName": "Saldo Akun Nonaktif", "reportGroup": "HPP", "amount": "60000.00"}
  ],
  "totalRevenue": "100000.00",
  "totalExpenses": "60000.00",
  "grossProfit": "40000.00",
  "operatingProfit": "40000.00",
  "profitBeforeTax": "40000.00",
  "profit": "40000.00"
}
```

## Contoh respons Neraca

`GET /api/v1/reports/balance-sheet?branchId=1&asOf=2026-11-30`

Pada fixture yang sama, Persediaan bersaldo nol, Modal sudah nonaktif, dan Neraca seimbang pada `100000.00`. [Perbandingan respons sebelum dan sesudah](api/REST_API.md#visibilitas-laporan-keuangan)

```json
{
  "entity": "Perusahaan Contoh",
  "branch": {"id": 1, "code": "TEST", "name": "Test Branch"},
  "currency": "IDR",
  "journalCount": 2,
  "subtotals": [
    {"category": "ASSET", "reportGroup": "ASET_LANCAR", "amount": "100000.00"},
    {"category": "EQUITY", "reportGroup": "MODAL", "amount": "60000.00"}
  ],
  "mappingIncomplete": false,
  "unmappedAccountCount": 0,
  "asOf": "2026-11-30",
  "assets": [
    {"accountCode": "0012", "accountName": "Kas", "reportGroup": "ASET_LANCAR", "amount": "100000.00"}
  ],
  "liabilities": [],
  "equity": [
    {"accountCode": null, "accountName": "Saldo Akun Nonaktif", "reportGroup": "MODAL", "amount": "60000.00"}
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

Untuk rekonsiliasi manual, Buku Besar menyajikan detail debit dan kredit. Pada Neraca, gunakan saldo awal dan mutasi hingga tanggal posisi. Saldo penyajian aset dan beban memakai debit dikurangi kredit. Liabilitas, ekuitas, dan pendapatan memakai kredit dikurangi debit. Jurnal penyesuaian, penutupan, atau pembalik yang diposting sebagai `GENERAL` ikut dihitung sesuai tanggal dan kategori akun.

## Pemeriksaan setelah integrasi

1. Muat kedua halaman dengan mode API. Ganti periode dan cabang, lalu cocokkan judul, data, dan identitas pada CSV serta PDF.
2. Uji apakah saldo aktif bertanda positif dan negatif tampil. Uji agregat nonaktif bertanda negatif, kode kosong, dan grup tanpa akun.
3. Uji subtotal nol dengan beberapa baris berlawanan tanda serta subtotal nol dengan daftar baris kosong. Judul grup dan subtotal harus tetap terlihat.
4. Bedakan metrik laba `null` dari `"0.00"`. Untuk pendapatan atau beban belum terpetakan, cocokkan indikator dengan backend meski beberapa akun diwakili satu baris agregat.
5. Cek status Neraca dan `difference` dari API. Pastikan Ekuitas Tercatat, Laba/Rugi Belum Ditutup, dan Total Ekuitas konsisten di layar dan ekspor.
6. Jalankan `npm run build` dan `npm run lint` di frontend. Gunakan respons di panduan ini sebagai fixture adapter, komponen, dan ekspor.

Kontrak lengkap tersedia di [REST API](api/REST_API.md#operasi-reports) dan [OpenAPI](api/openapi.json).
