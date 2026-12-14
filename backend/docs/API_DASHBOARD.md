# API Dashboard Keuangan

Kedua endpoint memakai cookie autentikasi SIA dan menerima pengguna aktif dengan role `ADMIN` atau `ACCOUNTANT`. Respons dashboard memakai IDR. Nominal dan persentase dikirim sebagai string desimal dua digit pecahan. `null` menunjukkan nilai belum tersedia. Nilai nol yang diketahui memakai `"0.00"`.

| Endpoint | Perilaku |
|---|---|
| `GET /api/v1/dashboard/filters` | Mengembalikan `defaultPeriod`, `timezone`, `branchFilterEnabled`, `branches`, dan `categories`. Setiap kategori menyebut widget yang dipengaruhi dalam `appliesTo`. |
| `GET /api/v1/dashboard` | Mengembalikan empat KPI, Arus Kas 12 bulan, komposisi beban, rincian pendapatan, Top Akun, transaksi terbaru, dan pembaruan thread AI milik pengguna. |

| Query dashboard | Default | Batas dan pengaruh |
|---|---|---|
| `period` | Bulan berjalan menurut `BUSINESS_TIMEZONE` | `YYYY-MM`. Bulan historis mencakup sebulan penuh. Bulan berjalan berakhir pada tanggal bisnis saat permintaan. |
| `branchId` | `all` | `branchFilterEnabled=false` untuk satu pembukuan. Pilihan cabang lain menghasilkan 422. |
| `categoryId` | `all` | Gunakan ID dari endpoint filter. Pilihan menyorot kelompok pada grafik yang terkait dan menyaring transaksi terbaru. Kartu, Top Akun dan arus kas mempertahankan cakupan pembukuan. |
| `transactionLimit` | `5` | Bilangan bulat 1–20. `metadata.transactionMatchCount` menghitung kecocokan sebelum limit. |

Parameter kalender, cabang, atau kategori yang invalid menghasilkan 422. Status 401 dan 403 memakai autentikasi dan role aplikasi. Konflik integritas data laporan menghasilkan 409. Widget kosong atau mapping kas yang belum disetujui dikirim dalam respons 200 beserta status per widget.

## Konfigurasi

| Variabel | Contoh dan aturan |
|---|---|
| `BUSINESS_NAME` dan `BUSINESS_TIMEZONE` | Nama pembukuan dan zona waktu bisnis. Dashboard memakai zona bisnis untuk default bulan serta tanggal cutoff hari ini. |
| `DASHBOARD_COVERAGE_START` | `2026-09-01`, setelah cut-off dan saldo awal direkonsiliasi. Jika kosong, dashboard memakai tanggal jurnal terposting pertama sebagai awal observasi. `metadata.coverageSource` membedakan `CONFIGURED`, `FIRST_POSTED_JOURNAL`, dan `UNKNOWN`. |
| `DASHBOARD_CASH_ACCOUNT_CODES` | `["1101","1102"]`. Isi setelah daftar kas, bank, setara kas, dan akun kas historis dikonfirmasi. Kode harus unik dan merujuk akun aset yang ada. Pengaturan `JOURNAL_CASH_BANK_ACCOUNT_CODES` dipakai untuk penomoran jurnal. |
| `DASHBOARD_ACCOUNT_GROUPS` | `{"4101":{"category":"REVENUE","code":"PENJUALAN_PRODUK","label":"Penjualan Produk"}}`. Objek keyed oleh kode akun. Kategori override harus sesuai master akun. Akun tanpa override yang cocok memakai pos Reports. Pakai kode dan label yang konsisten untuk seluruh akun pada satu kelompok dan untuk periode pembanding. |

Pertahankan konfigurasi yang sudah disepakati jika laporan lama harus dapat direproduksi. Konfigurasi cakupan mengatur ketersediaan angka pada tanggal yang dipilih. Rekonsiliasi posisi dan nilai periode tetap memakai saldo dan mutasi sumber di Reports. Gunakan periode terbuka untuk pilot. Jurnal bertipe `GENERAL` yang dipakai sebagai penutup mengikuti aturan periode Laba Rugi yang berlaku saat ini.

## Kartu, grafik, dan aktivitas

- `kpis` memakai Laba Rugi dan posisi kas dari akun aset yang disetujui. Sparkline menyajikan enam titik. Kas memakai posisi tanggal akhir titik. Laba, pendapatan, dan beban memakai mutasi bulanan.
- `period.comparison` berisi tanggal kalender bulan sebelumnya. Untuk bulan berjalan, batasnya memakai nomor hari yang sama jika tersedia. Jika kedua rentang harian berbeda panjang, `changePct` dan `delta` bernilai `null` dengan `COMPARISON_LENGTH_MISMATCH`. Persentase memerlukan cakupan terkonfirmasi dan pembagi positif. Jika pembagi nol atau negatif dengan cakupan yang lengkap, perbandingan masih menyajikan selisih nominal dan arahnya.
- `cashFlow` menyediakan dua belas titik dengan basis `NET_PER_JOURNAL`. Transfer internal antar akun kas yang dicakup saling menghapus. `OPENING` memengaruhi `openingImpact`. Saldo penutup = saldo pembuka + opening impact + kas masuk − kas keluar. Grafik ini menyajikan ringkasan kas manajemen.
- `expenseComposition` dan `revenueBreakdown` mengelompokkan akun Laba Rugi satu kali dengan tanda saldo tetap utuh. Mode `SIGNED_BAR` menangani item negatif. Mode `LIST` digunakan untuk rincian bernilai nol atau periode kosong. Keduanya mengirim `sharePct=null`.
- `topAccounts` menyajikan sampai lima akun aset bersaldo positif. Penyebut `sharePct` adalah jumlah saldo akun yang ditampilkan. Gunakan `accountCode` dan `asOf` untuk membuka Buku Besar.
- `recentTransactions` menampilkan jurnal `GENERAL` terposting terbaru. Nilai menggunakan mutasi kas absolut ketika netonya terverifikasi dan nonnol, atau total debit jurnal pada transaksi nonkas, transfer internal, dan mapping belum tersedia. Gunakan `amountBasis` untuk label nominal dan `journalId` untuk membuka detail.
- `recentAiActivity` menyajikan waktu pembaruan thread dari MySQL sebagai `THREAD_UPDATED`. `threadId` berasal dari thread milik pengguna, termasuk ketika pembacanya berperan admin. Gunakan `actionCode=OPEN_AI_AGENT` untuk navigasi. Feed kosong yang tersedia memakai `NO_DATA`.

Satu respons dapat memuat `AVAILABLE`, `NO_DATA`, `PARTIAL_DATA`, `MISSING_MAPPING`, `NOT_SUPPORTED`, atau `UNDEFINED` sesuai widget. `reasonCode` membedakan penyebab seperti `HISTORY_BEFORE_CUTOVER`, `CASH_MAPPING_REQUIRED`, atau `NON_POSITIVE_BASE`. `metadata.profitLossJournalCount` dan `balanceSheetJournalCount` mengikuti cakupan masing-masing service Reports.

## Contoh dari fixture HTTP Oktober 2026

Cuplikan `GET /api/v1/dashboard?period=2026-10` dengan cakupan mulai 1 September 2026 dan akun Kas serta Bank terpetakan.

```json
{
  "period": {
    "key": "2026-10",
    "dateFrom": "2026-10-01",
    "dateTo": "2026-10-31",
    "asOf": "2026-10-31",
    "isPartialMonth": false,
    "comparison": {"dateFrom": "2026-09-01", "dateTo": "2026-09-30", "asOf": "2026-09-30"}
  },
  "kpis": {
    "totalRevenue": {"value": "125000.00", "status": "AVAILABLE"},
    "totalExpenses": {"value": "75000.00", "status": "AVAILABLE"},
    "netProfit": {"value": "50000.00", "status": "AVAILABLE"},
    "cashBalance": {
      "value": "135000.00",
      "status": "AVAILABLE",
      "comparison": {
        "previousValue": "50000.00",
        "delta": "85000.00",
        "changePct": "170.00",
        "direction": "UP",
        "status": "AVAILABLE",
        "reasonCode": null
      }
    }
  },
  "metadata": {
    "formulaVersion": "1",
    "coverageStart": "2026-09-01",
    "coverageSource": "CONFIGURED",
    "profitLossJournalCount": 3,
    "balanceSheetJournalCount": 5,
    "transactionMatchCount": 4,
    "unmappedAccountCounts": {"revenue": 0, "expenses": 0}
  }
}
```

Fixture yang sama menghasilkan aset dan ekuitas Rp160.000 pada Neraca. Saldo Bank Rp110.000 pada Top Akun sama dengan saldo akhir Buku Besar Bank. Mutasi Oktober memiliki saldo pembuka Rp50.000, kas masuk Rp100.000, dan kas keluar Rp15.000. Lihat [tes dashboard](../tests/test_dashboard.py).
