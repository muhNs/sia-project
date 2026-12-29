# REST API SIA

Dokumentasi kontrak backend Tahap 01–05 dengan pembaruan pembatalan transaksi AI Agent pada Tahap 08. Versi aplikasi pada skema adalah `0.1.0`. Acuan adalah working tree backend di atas Git HEAD `7c54c634e20bff0c3bfe14a9cd8862da7fe14f8d`.

**Status deployment.** Kode dan kontrak diverifikasi pada MySQL uji dengan Alembic head `06bf43e1a2c8`. Setelah audit, database tujuan `panarama_db` yang semula kosong dimigrasikan hingga head yang sama. Skema Referensi Jurnal sudah tersedia. Untuk mulai memakai endpoint berautentikasi, inisialisasi admin dan cabang sesuai kebutuhan. Hasil regresi dan perbedaan kontrak ada di [Verifikasi dan batasan deployment](#verifikasi-dan-batasan-deployment).

- [Integrasi, autentikasi dan akses](#integrasi-umum)
- [Contoh payload dan alur per tahap](#alur-dan-skema-bersama)
- [Katalog endpoint](#katalog-endpoint) dan [detail operasi](#detail-operasi)
- [Perubahan kontrak dan dampak UI](#perubahan-kontrak-dan-dampak-ui)

## Integrasi umum

- Base URL development contoh `http://localhost:8000/api/v1`. Base URL deployment contoh `https://api.example.com/api/v1`. Katalog di bawah memakai path lengkap setelah origin.
- Request dan response memakai `application/json` kecuali impor multipart, respons `204` tanpa body, dan halaman dokumentasi framework. API ekspor jurnal dan ledger mengirim JSON. UI dapat membuat berkas CSV dari respons.
- Tanggal bisnis `YYYY-MM-DD`, periode Dashboard `YYYY-MM`, dan zona waktu bisnis default `Asia/Jakarta`. Gunakan waktu yang dikirim backend untuk timestamp. Jaga nominal sebagai string desimal tanpa pemisah ribuan, contoh `"750000.00"`. `"0.00"` berarti nol. `null` berarti nilai tidak tersedia, belum dihitung, atau tidak berlaku sesuai field. Pertahankan tanda negatif pada saldo dan laporan.
- ID akun, pengguna, cabang, referensi, dan jurnal berupa integer. Kode akun berupa string dan unik di dalam satu cabang. Gunakan `accountId` sebagai identitas stabil, `accountCode` atau `kode_akun` pada antarmuka yang meminta kode, dan `branchId` bersama kode ketika kodenya berasal dari daftar lintas cabang. Thread AI memakai UUID string.
- Nama field mengikuti skema per modul. Contoh `page_size` pada daftar CoA, Jurnal, dan AI Agent, `pageSize` pada Users, Branches, Ledger, dan Referensi Jurnal. CoA memakai field Indonesia seperti `kode_akun` dan `report_group`. API AI Agent umumnya memakai `snake_case`. Prefix, alias, default, dan batas query ada di [detail operasi](#detail-operasi).
- Setiap modul mendefinisikan bentuk responsnya sendiri. Daftar umumnya berisi `items`, angka total, dan penanda halaman. Ledger memakai `entries` dan `pagination`. Periksa field respons spesifik sebelum membuat adapter generik.

### Sesi dan keamanan request

`POST /api/v1/auth/login` menerima `email` dan `password`. Respons `200` berisi profil. Server mengirim `access_token` pada path `/api/v1` dan `refresh_token` pada path `/api/v1/auth` melalui `Set-Cookie`. Keduanya `HttpOnly` dan `SameSite=Lax`. Flag `Secure` mengikuti konfigurasi backend. Gunakan browser dengan cookie credentials aktif, misalnya `withCredentials: true` pada Axios. Gunakan origin frontend yang ada pada allowlist CORS dan konfigurasi browser yang mengizinkan sesi same-site.

Untuk `POST`, `PUT`, `PATCH`, dan `DELETE`, termasuk login, refresh, dan logout, server memeriksa Origin yang diizinkan dan `X-Requested-With: XMLHttpRequest`. Header valid pada request dari origin yang diizinkan diperlukan juga untuk multipart. Browser mengatur boundary multipart saat menggunakan `FormData`. Kontrak sesi menggunakan cookie yang dikelola browser.

Gunakan `GET /api/v1/auth/session` saat memulihkan aplikasi. `401` berarti access cookie tidak valid/kedaluwarsa atau status sesi, pengguna, atau cabang sudah berubah. Coba satu refresh terkoordinasi dan ulangi request semula bila berhasil. Refresh merotasi kedua token dan mengembalikan `204`. Replay refresh cookie yang sudah diganti mencabut sesi terkait, jadi hindari refresh paralel. Jika refresh ditolak, arahkan pengguna masuk kembali. Logout mencabut sesi yang dikenali dan mengirim header penghapusan kedua cookie. Login yang dibatasi mengembalikan `429` dengan `Retry-After` dalam detik.

Contoh request login dengan placeholder dan respons sesi sintetis.

```json
{"email":"akuntan@example.com","password":"<password-akuntan>"}
```

```json
{
  "id": 2,
  "nama": "Akuntan Contoh",
  "email": "akuntan@example.com",
  "role": "ACCOUNTANT",
  "status": true,
  "branchId": 1,
  "branch": {"id":1,"code":"A","name":"Cabang Contoh A"}
}
```

Profil `ADMIN` mengembalikan `branchId: null` dan `branch: null`. Pada API Users, gunakan `name` dan `status` berupa `ACTIVE` atau `INACTIVE`. Respons `204` dibaca dari status dan header yang relevan.

### Role dan ruang lingkup cabang

| Modul | ADMIN | ACCOUNTANT aktif |
|---|---|---|
| Users | List, buat, detail, ubah, status, reset password | Profil sendiri melalui Auth |
| Branches | Kelola master cabang dan baca konfigurasi | Baca detail dan kelola konfigurasi cabang sendiri |
| CoA | Baca daftar semua cabang atau satu cabang, pilih satu cabang untuk detail/options | Baca, buat, impor, ubah dan hapus di cabang sendiri |
| Journals | Baca daftar, detail, dan ekspor, dengan filter cabang opsional | Baca jurnal satu cabang. Ubah, hapus, dan posting jurnal GENERAL sendiri sesuai status |
| Opening Balance | Baca satu cabang | Baca, buat, ubah dan posting saldo awal cabang sendiri |
| Ledger dan Reports | Baca satu cabang | Baca cabang sendiri |
| Dashboard | Baca satu cabang, atau ringkasan yang memberikan baris per cabang | Baca dashboard cabang sendiri, termasuk aktivitas AI miliknya |
| AI Agent | `403` | Hanya thread sendiri di cabangnya |
| Referensi Jurnal | Baca metadata dalam daftar, semua cabang atau satu cabang | Preview, impor, list, detail dan perubahan status di cabang sendiri |

Untuk ACCOUNTANT, hilangkan `branchId` dari query agar backend menggunakan penugasan pada sesi. Jika endpoint menerima `branchId`, ID lain menghasilkan `403`. Literal `all` biasanya `403`, dengan pengecualian `GET /dashboard` dan `/dashboard/filters` yang menerjemahkannya ke cabang sendiri. Pada daftar thread AI, kirim `page` dan `page_size` saja.

ADMIN mengirim satu `branchId` positif untuk ledger, laporan keuangan, dashboard, filter dashboard, saldo awal, detail CoA dan opsi akun. Tanpa ID atau dengan `all`, endpoint tersebut mengembalikan `422`. Daftar CoA, daftar/detail/ekspor jurnal, dan daftar referensi mengizinkan `all` atau query kosong untuk ADMIN. Daftar users menggunakan `branchId` integer sebagai filter administratif. API master cabang menggunakan `{branch_id}` pada path.

ID cabang eksplisit yang valid format tetapi tidak ditemukan mengembalikan `404` bagi ADMIN. Detail objek di luar scope umumnya `404`. Aksi terhadap jurnal milik akuntan lain pada cabang yang sama mengembalikan `403`. Menonaktifkan pengguna atau cabangnya mencabut sesi, termasuk ketika assignment cabang berubah saat request berjalan.

### Respons error

| HTTP | Bentuk dan penanganan |
|---|---|
| 401 | `{"detail":"Sesi autentikasi tidak valid."}` pada sesi invalid. Login memberi pesan kredensial generik. |
| 403 | `detail` string pada penolakan role, scope, Origin, atau header. Tinjau sesi, filter dan izin aksi. |
| 404 | `detail` string, atau kode `thread_not_found` pada AI Agent. Segarkan daftar dan cek scope. |
| 409 | Konflik data, kondisi jurnal, versi usulan, atau preview. Muat status terbaru sebelum mengulang. Referensi dan AI menyediakan kode dalam bentuk berbeda. |
| 413 | Batas upload atau dokumen referensi terlampaui. Pilih file lebih kecil. |
| 422 | `detail` berupa daftar validasi FastAPI dengan `loc`, `type`, `msg` dan kadang `input` / `ctx`, string saat aturan bisnis gagal, atau daftar masalah impor. Validasi field rahasia mengikuti bentuk yang disanitasi backend. |
| 429 | Pembatasan login atau reset password. Tunda percobaan sesuai `Retry-After` (detik). |
| 500 | Gangguan server, termasuk kegagalan menyimpan reset password. Isi respons bergantung pada handler. |
| 503 / 504 | Model/provider AI tidak tersedia atau mengalami timeout. Gunakan kode error, `thread_id` dan `can_retry` untuk menentukan pemulihan. |

Error bisnis contoh `{"detail":"Pilih satu cabang."}`. Untuk kegagalan konfirmasi reset, pola runtime adalah berikut.

```json
{"detail":[{"loc":["body","confirmPassword"],"type":"password_mismatch","msg":"Konfirmasi password baru tidak cocok."}]}
```

Handler AI memakai `{detail,code,thread_id?,issues?,snapshot?}`. Error impor CoA memakai `detail` array dengan `row`, `field`, `message`. Impor referensi dapat menambah `group` dan memakai `detail.code` pada konflik fingerprint.

## Alur dan skema bersama

### Tahap 01–02 · Users dan Branches

Buat cabang melalui Branches sebelum membuat akuntan. `BranchInput` menerima `code`, `name`, dan `address` opsional. `BranchResponse` menyertakan `id`, `status` boolean, `createdAt`, dan `updatedAt`. Daftar admin dapat menyaring `status=ACTIVE` untuk pemilih cabang penugasan. Saat akun sudah ditugaskan, gunakan `branchId` pada profil sesi untuk memilih scope UI.

`UserCreate` menerima `name`, `email`, `password`, `role` dan `branchId`. Role yang dapat dibuat melalui endpoint ini adalah `ACCOUNTANT` pada cabang aktif. Administrator tunggal berasal dari proses seed. `UserUpdate` menerima `name`, `email`, `role`, `status`, dan `branchId`. Nama admin dapat diubah. Role, email, dan status admin dilindungi. Email dinormalisasi dan unik. Permintaan pengalihan akuntan ke cabang lain dapat konflik bila ada jurnal DRAFT atau thread AI terbuka. Pindah cabang dan nonaktif mencabut sesi target.

```json
{"name":"Akuntan Contoh","email":"akuntan@example.com","password":"<password-baru>","role":"ACCOUNTANT","branchId":1}
```

Reset melalui `POST /api/v1/users/{user_id}/reset-password` memerlukan password admin yang sedang login. Password baru harus 8–128 karakter, lolos pemeriksaan password mudah ditebak, berbeda dari password saat ini dan sama dengan konfirmasi. Reset sukses mengembalikan `204`, dan semua sesi akuntan tersebut dicabut. Contoh berikut memakai placeholder yang harus diisi saat submit.

```json
{"adminPassword":"<password-admin>","newPassword":"<password-baru>","confirmPassword":"<password-baru>"}
```

Konfigurasi cabang memisahkan `journalCashBankAccountCodes` untuk nomor jurnal, `dashboardCashAccountCodes` untuk widget kas, dan `dashboardCoverageStart` untuk awal data dashboard yang dikonfirmasi. `PUT` mengirim nilai lengkap. Daftar kosong mereset mapping terkait dan tanggal `null` memakai awal observasi dashboard. Kode kas harus ada di cabang dengan kategori `ASSET` dan tidak berulang dalam masing-masing daftar. `dashboardAccountGroups` adalah field kompatibilitas lama. Perubahan klasifikasi diproses lewat Report Group di CoA. Header `X-Accounting-Config-Impact` menandai bahwa perubahan dapat memengaruhi tampilan dashboard periode sebelumnya.

```json
{"journalCashBankAccountCodes":["1001","1002"],"dashboardCashAccountCodes":["1001","1002"],"dashboardCoverageStart":"2026-11-01"}
```

### Tahap 02–03 · CoA dan Report Group

`AccountInput` memakai kode dan nama akun, kategori, Report Group, saldo normal `DEBIT` atau `CREDIT`, dan status `ACTIVE` atau `INACTIVE`. `subkategori_akun` opsional. Response akun menambah `accountId`, `branchId`, `branch`, dan timestamp. `GET /api/v1/coa/options` mengembalikan ringkasannya dalam casing camelCase, termasuk `accountId`, `accountCode`, `accountName`, `branchId`, `category`, `normalBalance`, `status` dan `reportGroup`.

```json
{
  "kode_akun":"1001","nama_akun":"Kas Tunai","kategori_akun":"ASSET",
  "report_group":"ASET_LANCAR","saldo_normal":"DEBIT","status":"ACTIVE"
}
```

Ambil daftar pilihan dari `GET /api/v1/coa/report-groups?kategori_akun=ASSET`. Registry berikut mengikat tiap grup pada kategorinya.

| Kategori | Report Group | Label |
|---|---|---|
| ASSET | ASET_LANCAR | Aset Lancar |
| ASSET | ASET_TIDAK_LANCAR | Aset Tidak Lancar |
| LIABILITY | LIABILITAS_JANGKA_PENDEK | Liabilitas Jangka Pendek |
| LIABILITY | LIABILITAS_JANGKA_PANJANG | Liabilitas Jangka Panjang |
| EQUITY | MODAL | Modal |
| EQUITY | SALDO_LABA | Saldo Laba |
| EQUITY | EKUITAS_LAIN | Ekuitas Lain |
| REVENUE | PENJUALAN | Penjualan |
| REVENUE | PENGHASILAN_OPERASIONAL_LAIN | Penghasilan Operasional Lain |
| REVENUE | PENGHASILAN_LAIN | Penghasilan Lain |
| EXPENSE | HPP | HPP / COGS |
| EXPENSE | BEBAN_OPERASIONAL | Beban Operasional |
| EXPENSE | BEBAN_KEUANGAN | Beban Keuangan |
| EXPENSE | BEBAN_LAIN | Beban Lain |
| EXPENSE | BEBAN_PAJAK_PENGHASILAN | Beban Pajak Penghasilan |

`report_group=BELUM_DIPETAKAN` menyaring akun historis dengan `report_group: null`. Nilai ini juga dapat tampil sebagai indikator pada laporan. Gunakan salah satu dari 15 grup di atas saat menulis akun. Jika grup akun yang sudah dipakai jurnal POSTED berubah, request pertama dapat mendapat `409`. Minta keputusan pengguna karena perubahan dapat mengubah subtotal historis, lalu ulangi payload lengkap dengan `confirmReportGroupChange: true`. Kategori dan saldo normal dikunci setelah akun dipakai pada jurnal POSTED.

Impor CoA menerima `multipart/form-data` dengan `file`. Gunakan CSV UTF-8/BOM dengan koma atau titik koma, atau XLSX dengan data pada sheet pertama. Header wajib `TYPE`, `KODE`, `AKUN`, `REPORT_GROUP`, dengan `SUBKATEGORI` opsional. Kolom `TYPE` menerima Aset, Liabilitas, Ekuitas, Income/Pendapatan, atau Cost/Beban/Biaya. Isi `REPORT_GROUP` dengan kode atau label grup yang cocok. Untuk grup Penjualan, gunakan `PENJUALAN` atau `Penjualan`. Baris akun baru menjadi aktif, dan akun identik yang dilewati mempertahankan status. Konflik atau kesalahan baris menggagalkan impor. Contoh CSV sintetis berikut menghasilkan `{"created":2,"skipped":0}` pada cabang tanpa kedua kode akun tersebut.

```csv
TYPE,KODE,AKUN,REPORT_GROUP
Aset,1700,Peralatan,ASET_TIDAK_LANCAR
Pendapatan,4101,Penjualan,PENJUALAN
```

Revisi Alembic `94c3e7b28a16` mengganti kode grup Penjualan di seluruh cabang. Gunakan `PENJUALAN` untuk filter CoA dan `REVENUE.PENJUALAN` untuk `categoryId` dashboard. Terapkan revisi bersama versi backend dan frontend yang memakai kode baru. Untuk rollback, buat backup lalu downgrade ke `06bf43e1a2c8` dan jalankan versi aplikasi yang sesuai dengan revisi tersebut.

### Tahap 02 · Journals dan Opening Balance

Buat satu draft dengan satu item di `journals`. Untuk batch, kirim sampai 100 item utuh pada endpoint yang sama. Tiap jurnal memuat 2–200 baris. Tiap baris mengisi tepat satu sisi positif, total debit dan kredit harus positif dan sama, dan satu akun tidak boleh dipakai pada kedua sisi. Akun wajib aktif di cabang sesi. Nominal input berupa string nonnegatif dengan maksimal 17 digit bulat dan 2 angka desimal. Tanggal transaksi berupa tanggal kalender. Untuk jurnal umum, teks deskripsi maksimal 2.000 karakter. Dua contoh request berikut memakai `POST /api/v1/journals/batch`. Sertakan `Idempotency-Key: demo-jurnal-001` untuk request pertama dan key baru untuk batch yang berbeda.

```json
{
  "source": "MANUAL",
  "journals": [{
    "transactionDate": "2026-11-02",
    "description": "Penjualan jasa uji",
    "lines": [
      {"accountCode":"1001","debit":"100000.00","credit":"0.00"},
      {"accountCode":"4001","debit":"0.00","credit":"100000.00"}
    ]
  }]
}
```

```json
{
  "source": "MANUAL",
  "journals": [
    {
      "transactionCode": "DEMO-101",
      "transactionDate": "2026-11-03",
      "description": "Pendapatan jasa tunai",
      "lines": [
        {"accountCode":"1001","debit":"200000.00","credit":"0.00"},
        {"accountCode":"4001","debit":"0.00","credit":"200000.00"}
      ]
    },
    {
      "transactionDate": "2026-11-04",
      "description": "Beban listrik tunai",
      "lines": [
        {"accountCode":"6001","debit":"50000.00","credit":"0.00"},
        {"accountCode":"1001","debit":"0.00","credit":"50000.00"}
      ]
    }
  ]
}
```

`transactionCode` opsional. Kode yang dikirim dipakai sebagai nomor manual dan harus unik per cabang. Saat kosong, backend memberi nomor `TRX-YYYYMMDD-<jenis>-<urutan lima digit>` berdasarkan tanggal bisnis pembuatan dan mutasi kas yang dikonfigurasi (`IN`, `OUT`, `TRF`, `GEN`). Gunakan kembali key hanya untuk request identik yang belum diketahui hasilnya. Key dan hash payload diperiksa per cabang, pembuat, dan operasi. Replay sukses mengembalikan hasil sebelumnya selama hasil itu masih tersedia. Perubahan payload dengan key yang sama memberi `409`.

```json
{"created":1,"journalIds":[2],"transactionCodes":["TRX-20261218-IN-00001"],"cashClassificationConfigured":true}
```

`JournalResponse` berisi ID jurnal, `branch`, `branchId`, nomor, tanggal, `type`, `source`, `status`, ID pembuat (`createdBy`), nama pembuat (`createdByName`), dan `lines`. Nama diambil dari profil pengguna. Untuk jurnal Asisten AI, pembuat adalah akuntan yang menyetujui penyimpanan draft melalui aksi `approve`. `DRAFT` tersimpan untuk review. Pembuat dapat mengganti draft GENERAL lewat PUT dan dapat menghapusnya. `POST /api/v1/journals/{journal_id}/post` mengunci status menjadi `POSTED` sesudah memeriksa akun dan saldo. Ledger, laporan, dan nilai keuangan Dashboard menghitung jurnal POSTED.

`OpeningBalancePayload` memakai `openingDate`, `description`, dan `lines` dengan format nominal yang sama. Pilih akun aktif kategori `ASSET`, `LIABILITY`, atau `EQUITY`, maksimal satu baris per akun. Server memastikan satu jurnal OPENING per cabang. Saat belum ada, GET mengembalikan JSON `null`. Saat sudah ada DRAFT, gunakan PUT untuk mengganti isi. POST aksi `/{journal_id}/post` melakukan validasi ulang. Setelah POSTED, saldo awal terkunci. Tanggal menggunakan tanggal yang dipilih di request. Layanan memeriksa tanggal kalender dan status saldo awal. Riwayat jurnal umum yang sudah ada tidak menjadi kondisi blokir tambahan pada alur ini.

```json
{
  "openingDate":"2026-11-01",
  "description":"Saldo awal sintetis",
  "lines":[
    {"accountCode":"1001","debit":"250000.00","credit":"0.00"},
    {"accountCode":"3101","debit":"0.00","credit":"250000.00"}
  ]
}
```

`OpeningBalanceResponse` berisi `journalId`, `transactionCode` dengan prefix `OPEN-`, `openingDate`, `type`, `status`, `description`, `totalDebit`, `totalCredit`, dan `lines`. Identitas cabang mengikuti sesi atau parameter pembacaan.

### Tahap 02–03 · Ledger, Reports dan Dashboard

**Ledger.** Contoh pembacaan admin memakai `GET /api/v1/ledger?branchId=1&accountCode=1001&dateFrom=2026-11-01&dateTo=2026-11-30`. Saldo awal periode mencakup transaksi POSTED sebelum tanggal mulai dan jurnal OPENING pada tanggal mulai. Mutasi mencakup tanggal awal dan akhir, dengan OPENING pada tanggal awal sudah masuk saldo awal. Urutan entri adalah tanggal, prioritas OPENING, ID jurnal, nomor baris. Running balance memasukkan entri pada halaman sebelumnya. Tanda nilai mengikuti saldo normal akun. Tampilkan field `openingBalanceSide`, `runningBalanceSide`, dan `closingBalanceSide` yang dikirim backend. Sisi bernilai `null` saat saldo nol. Cuplikan `summary` dari respons uji sesudah posting satu jurnal.

```json
{"openingBalance":"250000.00","openingBalanceSide":"DEBIT","totalDebit":"100000.00","totalCredit":"0.00","closingBalance":"350000.00","closingBalanceSide":"DEBIT"}
```

**Laba rugi.** `GET /api/v1/reports/profit-loss?branchId=1&dateFrom=2026-11-01&dateTo=2026-11-30` memakai rentang inklusif. Backend menghitung `profit` dari total pendapatan dikurangi total beban. `grossProfit` memakai subtotal grup `PENJUALAN` dikurangi HPP bila ada akun relevan. `operatingProfit` menambahkan penghasilan operasional lain dan mengurangi beban operasional. `profitBeforeTax` menambahkan penghasilan lain dan mengurangi beban keuangan serta beban lain. Bila ada saldo pendapatan/beban nonnol yang belum dipetakan, `mappingIncomplete` bernilai `true` dan `unmappedAccountCount` menjelaskan cakupannya. `grossProfit`, `operatingProfit`, dan `profitBeforeTax` menjadi `null`, sementara total pendapatan, beban, dan `profit` tetap mencakup akun tersebut. Tanpa jurnal yang relevan, tampilkan keadaan kosong berdasarkan `journalCount` dan nilai agregat.

**Neraca.** `GET /api/v1/reports/balance-sheet?branchId=1&asOf=2026-11-30` menghitung saldo hingga tanggal tersebut. `totalEquity` mencakup `recordedEquity` dan `unclosedEarnings` kumulatif. `difference` adalah aset dikurangi liabilitas dan ekuitas. Gunakan `isBalanced` untuk indikator balance dan `mappingIncomplete` untuk peringatan pemetaan. Kedua laporan memakai `subtotals` dari backend dengan `category`, `reportGroup`, dan `amount`. Saldo kontra-akun dapat negatif. Tampilkan desimal sesuai tanda dan pakai kategori/grup dari respons.

<a id="visibilitas-laporan-keuangan"></a>

**Visibilitas Laba Rugi dan Neraca.** Render grup dari `subtotals` dan ambil barisnya dari daftar kategori yang sesuai (`revenue`, `expenses`, `assets`, `liabilities`, atau `equity`). Gunakan `category` dan `reportGroup` bersama sebagai identitas grup. Backend menyembunyikan akun bersaldo nol serta grup yang seluruh saldonya nol atau tidak memiliki akun. Subtotal nol tetap dikirim saat saldo akun nonnol saling mengimbangi. Daftar grup dan barisnya dapat kosong meskipun `journalCount` positif. [Panduan integrasi frontend](../API_REPORTS.md)

Saldo jurnal POSTED untuk akun INACTIVE tetap masuk perhitungan. Jika jumlah saldo akun nonaktif dalam satu kategori dan grup nonnol, daftar kategori memuat satu baris `accountName: "Saldo Akun Nonaktif"` dengan `accountCode: null` dan nominal desimal bertanda. Jika saldo antar akun nonaktif saling mengimbangi hingga nol, baris agregat tidak dikirim dan subtotal grup tetap tersedia. Gunakan subtotal, total laporan, dan indikator pemetaan dari backend. Nilai `null` pada metrik laba tetap menandakan metrik tidak tersedia. Detail jurnal dalam cakupan laporan yang memiliki debit atau kredit `null` menghasilkan `409`.

Cuplikan respons berikut memakai data yang sama sebelum dan sesudah pembaruan. HPP dan Modal sudah berstatus INACTIVE, sedangkan saldo Persediaan nol. Cuplikan menghilangkan field lain untuk menyorot perubahan.

Laba Rugi sebelum pembaruan menampilkan rincian HPP dan juga mengirim grup kosong seperti Bunga (`BEBAN_KEUANGAN`).

```json
{
  "expenses": [{"accountCode":"5101","accountName":"HPP","reportGroup":"HPP","amount":"60000.00"}],
  "grossProfit": "40000.00",
  "operatingProfit": "40000.00",
  "profitBeforeTax": "40000.00",
  "profit": "40000.00"
}
```

Laba Rugi sesudah pembaruan mengirim dua grup pada contoh ini, yaitu `PENJUALAN` dan `HPP`.

```json
{
  "expenses": [{"accountCode":null,"accountName":"Saldo Akun Nonaktif","reportGroup":"HPP","amount":"60000.00"}],
  "grossProfit": "40000.00",
  "operatingProfit": "40000.00",
  "profitBeforeTax": "40000.00",
  "profit": "40000.00"
}
```

Neraca sebelum pembaruan menampilkan Persediaan bersaldo nol dan rincian Modal.

```json
{
  "assets": [
    {"accountCode":"0012","accountName":"Kas","reportGroup":"ASET_LANCAR","amount":"100000.00"},
    {"accountCode":"1201","accountName":"Persediaan","reportGroup":"ASET_LANCAR","amount":"0.00"}
  ],
  "equity": [{"accountCode":"3101","accountName":"Modal Pemilik","reportGroup":"MODAL","amount":"60000.00"}],
  "totalAssets": "100000.00",
  "liabilitiesAndEquity": "100000.00",
  "isBalanced": true
}
```

Neraca sesudah pembaruan mengirim dua grup pada contoh ini, yaitu `ASET_LANCAR` dan `MODAL`.

```json
{
  "assets": [{"accountCode":"0012","accountName":"Kas","reportGroup":"ASET_LANCAR","amount":"100000.00"}],
  "equity": [{"accountCode":null,"accountName":"Saldo Akun Nonaktif","reportGroup":"MODAL","amount":"60000.00"}],
  "totalAssets": "100000.00",
  "liabilitiesAndEquity": "100000.00",
  "isBalanced": true
}
```

**Dashboard.** ADMIN pilih cabang lewat `GET /api/v1/branches`, lalu ambil `/dashboard/filters?branchId=1` dan `/dashboard?branchId=1&period=2026-11` pada prefix `/api/v1`. Periode default adalah bulan berjalan dalam zona waktu bisnis. Bulan berjalan berakhir pada tanggal bisnis saat ini, dan periode masa depan ditolak. KPI pendapatan, beban, dan laba bersih berasal dari laporan. Cash balance dan cash flow memakai mapping kas cabang. Perubahan kas dalam satu jurnal dinilai sebagai arus neto. Saldo awal kas ditampilkan lewat `openingImpact`, terpisah dari `cashIn` dan `cashOut`. `categoryId` dari filter memengaruhi chart pendapatan/beban dan daftar transaksi sesuai `appliesTo`. KPI keseluruhan tetap dihitung pada periode terpilih.

`metadata` Dashboard memuat awal dan sumber coverage, pertama kali jurnal POSTED, serta informasi pemetaan. `NO_DATA` berarti data tidak tersedia untuk widget, `PARTIAL_DATA` menandakan cakupan sebagian, `MISSING_MAPPING` dengan `CASH_MAPPING_REQUIRED` menandakan konfigurasi kas yang belum dapat dipakai. Perbandingan tertentu dapat `UNDEFINED`. Pertahankan status dan nilai `null` untuk menentukan tampilan, termasuk bila widget lain tetap tersedia. `recentAiActivity` adalah aktivitas thread milik akuntan yang sedang login, dengan ringkasan tanpa isi chat. Untuk admin widget itu `NOT_SUPPORTED`. `GET /api/v1/dashboard/branches-summary` memberi `period` dan `items` per cabang dengan `active`, `coverage`, `journalCount`, `revenue`, `expenses`, `netProfit`.

### Tahap 04 dan 08 · AI Agent

Mulai dengan `POST /api/v1/ai-agent/threads`. `message` menerima 1–20.000 karakter. `model_key` opsional, maksimum 64 karakter, dan pilihannya berasal dari `/models`. Katalog runtime `items` berisi `model_key`, `label` dan `kind` (`single` atau `combination`) serta `default_model_key`. Model default mengikuti server dan dapat bernilai `null`. Contoh start untuk satu transaksi dan untuk batch.

```json
{"message":"Catat beban listrik restoran Rp750.000 pada 30 November 2026 lewat Bank BCA","model_key":"gpt"}
```

```json
{"message":"Pendapatan jasa tunai Rp100.000\nTagihan listrik Rp50.000","model_key":"gpt"}
```

Jika deskripsi transaksi rutin sudah menentukan jurnal, agent tidak memerlukan jawaban tambahan tentang pencatatan sebelumnya. `tunai` memilih akun kas aktif yang cocok di CoA cabang, dan tanggal yang tidak disebut menggunakan tanggal bisnis saat ini. Contoh `catat pemasukan dari penjualan makanan sebesar 2 juta dengan pembayaran tunai` dapat diproses tanpa tanggal eksplisit. Jika metode pembayaran atau informasi lain mengubah debit/kredit dan masih ambigu, periksa `questions` per transaksi dan `domain_question` pada snapshot.

State dikirim sebagai snapshot JSON HTTP. Setelah create, action, atau memuat thread, sinkronkan `thread_id`, `status`, `proposal_version`, `can_approve`, `can_retry`, `messages`, `transactions`, dan `saved_journals`. Snapshot transaksi menyediakan `transaction_id`, fakta, `questions`, `issues`, `edit_issues`, serta baris dengan `account_code` dan `account_name`. Gunakan `waiting_for` sebagai konteks saat masih menunggu respons pengguna. Scope thread mengikuti pemilik dan cabang. Daftar thread akan mengembalikan `422` bila `branchId` disertakan.

| Status thread | Interaksi |
|---|---|
| PROCESSING | Tunggu pemrosesan atau ambil snapshot. Bila `can_retry=true`, pemrosesan sebelumnya gagal dan dapat dilanjutkan lewat retry. |
| NEEDS_CLARIFICATION | Kirim `clarify` untuk pertanyaan tingkat thread atau target transaksi. Edit tersedia bila graph sudah di tahap review transaksi dan perubahan dapat divalidasi. Cancel dapat mengakhiri thread. |
| NEEDS_CORRECTION | Kirim `edit` terstruktur atau `clarify` untuk meminta koreksi, lalu gunakan hasil validasi terbaru. Jika semua transaksi dibatalkan, pulihkan transaksi sebelum menyetujui. |
| READY_FOR_REVIEW | Composer tetap dapat mengirim revisi ke thread yang sama melalui `clarify`. `edit` mengganti field tertentu. `approve` boleh saat `can_approve=true`. `cancel` menutup thread. |
| CANCELLED | Terminal. Pertahankan histori sebagai baca saja. |
| DRAFT_SAVED | Terminal. Buka jurnal melalui `saved_journals`. Ulangan approval dengan versi yang sama mengembalikan hasil tersimpan. |

| Status transaksi | Arti |
|---|---|
| PARSED | Fakta transaksi telah diekstrak. |
| CLASSIFIED | Akun telah diklasifikasi dan usulan memasuki validasi. |
| NEEDS_CLARIFICATION | Masih ada fakta atau pilihan yang diperlukan. |
| NEEDS_CORRECTION | Usulan perlu koreksi sebelum dapat disetujui. |
| VALID | Baris telah lulus validasi. Approval memerlukan minimal satu transaksi aktif dan semua transaksi aktif harus VALID. |
| CANCELLED | Usulan dikeluarkan dari batch aktif. ID, nomor urut dan histori tetap tersedia untuk review dan pemulihan. |

Aksi memakai `POST /api/v1/ai-agent/threads/{thread_id}/actions` dan `proposal_version` dari snapshot terakhir. `clarify` dapat menjawab atau merevisi tanggal, deskripsi, nominal dan akun jika maksud dan targetnya jelas. Untuk batch, kirim `transaction_id` bila transaksi sudah diketahui. Saat target masih ambigu, agent meminta pengguna memilih dan mempertahankan usulan sebelumnya. Gunakan edit terstruktur untuk pembagian nominal antarbaris atau beberapa perubahan yang harus presisi. `changes` memerlukan minimal satu field non-null. Bila mengirim `lines`, sertakan seluruh himpunan baris untuk transaksi itu. Nama field di dalam baris input adalah `accountCode`, mengikuti input jurnal umum, sementara output thread memakai `account_code`.

```json
{"action":"clarify","proposal_version":1,"answer":"Ganti Kas Tunai menjadi Bank BCA"}
```

```json
{
  "action":"edit",
  "proposal_version":2,
  "transaction_id":"52b86895-adb6-50af-a762-1218aa824abd",
  "changes":{
    "description":"Listrik dibayar lewat bank",
    "transaction_date":"2026-11-30",
    "lines":[
      {"accountCode":"6001","debit":"750000.00","credit":"0.00"},
      {"accountCode":"1002","debit":"0.00","credit":"750000.00"}
    ]
  }
}
```

Cuplikan snapshot dari uji provider tiruan setelah revisi teks. Perubahan berhasil menaikkan versi dari 1 ke 2.

```json
{
  "status":"READY_FOR_REVIEW","proposal_version":2,"can_approve":true,
  "transactions":[{
    "transaction_id":"52b86895-adb6-50af-a762-1218aa824abd","status":"VALID",
    "lines":[
      {"account_code":"6001","account_name":"Beban Listrik","debit":"750000.00","credit":"0.00"},
      {"account_code":"1002","account_name":"Bank BCA","debit":"0.00","credit":"750000.00"}
    ]
  }]
}
```

```json
{"action":"approve","proposal_version":2}
```

Cuplikan respons approval `200`. Backend menyimpan draft secara atomik setelah persetujuan eksplisit. Posting memakai aksi jurnal oleh pembuat setelah itu.

```json
{
  "status":"DRAFT_SAVED","proposal_version":2,"can_approve":false,"can_retry":false,
  "saved_journals":[{
    "journal_id":4,"transaction_code":"TRX-20261218-OUT-00001",
    "transaction_id":"52b86895-adb6-50af-a762-1218aa824abd"
  }]
}
```

Alternatif alur sebelum approval adalah `{"action":"cancel","proposal_version":2}`. Pergantian model memakai `PATCH /api/v1/ai-agent/threads/{thread_id}/model` dengan contoh `{"model_key":"gemini"}`. Hasil memuat `thread_id`, `model_key`, `updated_at`. Model baru berlaku pada pemrosesan setelah perubahan dalam thread aktif.

#### Membatalkan atau memulihkan transaksi dalam batch

Gunakan endpoint aksi thread yang sama. `cancel_transaction` mengeluarkan transaksi dari batch aktif. `restore_transaction` mengaktifkannya dan memeriksa ulang CoA serta aturan jurnal. Kirim 1–100 `transaction_ids` unik dari snapshot thread. `cancel` tetap mengakhiri seluruh sesi.

```json
{"action":"cancel_transaction","proposal_version":3,"transaction_ids":["txn_001","txn_003"]}
```

```json
{"action":"restore_transaction","proposal_version":4,"transaction_ids":["txn_001"]}
```

Pesan `{"action":"clarify","answer":"Batalkan transaksi pertama","proposal_version":3}` juga dapat mengeluarkan transaksi. Target dapat berupa jurnal atau transaksi, angka, ordinal, atau bentuk seperti `ke dua` dan `terakhir`. Saat target ambigu atau pilihan di UI berbeda dari isi pesan, agent mempertahankan usulan dan meminta target yang tepat. Pemilihan target berikutnya menggunakan instruksi yang tersimpan pada checkpoint. Dalam satu pesan, contoh `batalkan transaksi pertama dan ubah nominal transaksi kedua menjadi 5 juta` diterapkan sebagai satu perubahan setelah kedua aksi valid.

Snapshot memuat `sequence` stabil per transaksi, `affected_transaction_ids` untuk perubahan aktual, serta `transaction_summary` dengan count `total`, `active`, `cancelled`, `valid`, `needs_clarification`, `needs_correction`, nominal aktif `total_debit` / `total_credit`, dan `ready`. Total nominal berasal dari proposal aktif yang tersedia. Proposal yang telah dibatalkan dapat tetap ditampilkan untuk histori. Gunakan status transaksi dan `saved_journals` untuk membedakan usulan yang dikeluarkan dari jurnal yang benar-benar disimpan.

Ulangan aksi terhadap transaksi yang sudah dalam kondisi yang diminta mempertahankan versi usulan. Versi bertambah saat ada perubahan material. ID yang tidak ada pada thread untuk aksi terstruktur memberi `404 transaction_not_found`. ID berulang atau payload invalid memberi `422`. Versi lama atau thread terminal memberi `409`. Edit terstruktur terhadap transaksi dibatalkan memberi `409 transaction_cancelled`. Jika semua transaksi dibatalkan, thread tetap terbuka untuk dipulihkan dan `can_approve` bernilai `false`.

Jika `409 stale_version`, ambil snapshot terbaru dan minta review atas usulan baru. `409 session_conflict` menunjukkan operasi yang berkonflik, `batch_not_ready` meminta penyelesaian transaksi, dan `session_finished` menunjukkan thread terminal. `422 invalid_edit` dapat menyertakan `issues` dan `snapshot` agar editor menampilkan masalah dan memakai versi yang berlaku. `invalid_transaction` berarti target sudah tidak sesuai, dan `invalid_model` berarti pilihan tidak terdaftar. `503 model_unavailable`, `provider_rate_limited`, `provider_busy`, `provider_auth_error`, `provider_model_not_found` atau `provider_quota_exhausted` menunjukkan masalah ketersediaan yang perlu ditangani menurut kode. `504 provider_timeout` dapat menyertakan `thread_id`. Muat snapshot itu, lalu jika `can_retry=true` panggil `POST /api/v1/ai-agent/threads/{thread_id}/actions?retry=true` tanpa body. `409 retry_required` juga mengarahkan ke alur ini. Retry memakai checkpoint yang sama.

#### Progres dengan SSE

Kirim `Accept: text/event-stream` pada `POST /api/v1/ai-agent/threads` atau `POST /api/v1/ai-agent/threads/{thread_id}/actions`, termasuk aksi retry. Kirim cookie autentikasi dan header mutasi seperti pada request JSON. Respons default tetap `application/json`.

| Event | Isi `data` |
| --- | --- |
| `session` | `thread_id` setelah sesi baru tercatat. |
| `progress` | `phase` dengan nama node LangGraph yang sedang dimulai. |
| `snapshot` | `ThreadSnapshot` lengkap saat operasi selesai atau workflow menunggu tindakan pengguna. |
| `error` | `status` yang setara dengan status HTTP serta kode dan detail error. Event dapat menyertakan `thread_id`, `issues`, atau `snapshot`. |

Stream berakhir setelah `snapshot` atau `error`. Selama menunggu node, server dapat mengirim komentar `keep-alive`. Error autentikasi dan bentuk request yang diperiksa sebelum stream dimulai tetap memakai respons HTTP JSON. Jika koneksi terputus, baca ulang `GET /api/v1/ai-agent/threads/{thread_id}` untuk memeriksa hasil sebelum meneruskan tindakan.

### Tahap 05 · Referensi Jurnal

Impor menyimpan contoh historis untuk retrieval AI per cabang. Pencatatan jurnal, ledger dan saldo memakai data jurnal tersendiri. Daftar referensi menyertakan `total` untuk filter aktif, misalnya `GET /api/v1/journal-references?status=ACTIVE&pageSize=1`. `total` adalah jumlah referensi sesuai filter. Penggunaan pada satu usulan dapat terlihat pada `reference_ids` transaksi AI.

1. Kirim `POST /api/v1/journal-references/preview` sebagai `multipart/form-data`, dengan `file` wajib dan `options` sebagai string JSON opsional. Lihat `sheets`, `headers`, `sampleRows`, `suggestedMapping` dan `requiredFields`. Untuk XLSX, pilih sheet dan baris header. Untuk CSV, pilih delimiter bila deteksi ambigu.
2. Petakan kolom dan ulangi preview dengan file dan opsi final. Periksa `valid`, `duplicates`, `inactiveDuplicates`, `conflicts`, `invalid`, `examples`, `errors`, `warnings` dan `fingerprint`. Preview dapat mengembalikan `200` dengan daftar error atau belum ada fingerprint. Lanjutkan jika ada fingerprint final, tanpa konflik atau baris invalid yang menghalangi commit.
3. Kirim `POST /api/v1/journal-references/import` dengan file yang sama, string JSON `options` final dan `expectedFingerprint` dari respons preview. Jika fingerprint berubah karena file, opsi, CoA atau keadaan impor berbeda, ambil preview ulang dengan konteks terkini.
4. Jika insert terjadi, status `201`. Exact duplicate dilewati tanpa membuat record baru, termasuk yang sudah INACTIVE. Jika semua dilewati, status `200`. Jika kode/tanggal sumber bertabrakan dengan versi ACTIVE yang berbeda, tinjau detail, ubah versi lama menjadi INACTIVE bila dikehendaki, lalu preview ulang. Import diproses atomik per cabang.

| Field `options` | Format |
|---|---|
| `sheet` | Nama sheet XLSX yang terlihat, jika perlu pilih dari `sheets`. |
| `headerRow` | Indeks baris berbasis 1, rentang 1–10.001. Bila kosong, server mencari baris header. |
| `delimiter` | `","` atau `";"` untuk CSV, abaikan untuk XLSX. |
| `numberFormat` | `auto` (default), `id-ID`, atau `en-US`. Pilih eksplisit untuk nominal ambigu. |
| `dateFormat` | `auto` (default), `ISO`, `DMY`, atau `MDY`. Tanggal opsional, tanpa komponen jam. |
| `mapping` | Objek yang memetakan nama field ke indeks kolom integer 0–49. Indeks unik dan harus ada dalam header. Wajib saat commit. |

Kolom wajib `journal_code`, `description`, `account_code`, `debit`, `credit`. Kolom `transaction_date` dan `account_name` opsional. Satu baris file untuk satu baris akuntansi. Kode jurnal mengelompokkan baris per tanggal dalam file. Tanggal kosong dapat mewarisi satu tanggal untuk kode yang sama, dan menjadi ambigu bila ada beberapa tanggal untuk kode itu. Isi deskripsi pada minimal satu baris grup tanpa deskripsi yang saling berbeda. Per grup harus ada 2–100 baris dengan akun valid, dan total debit/kredit positif serta seimbang. Nama akun dipakai sebagai informasi pembanding. Kode/ID CoA menentukan akun yang sebenarnya.

File menerima CSV UTF-8 dengan atau tanpa BOM, atau XLSX. Maksimum ukuran file 5 MiB, request multipart 5 MiB + 32 KiB, satu file, dan setiap bagian teks maksimal 8 KiB. Batas file mencakup 10.001 baris fisik, 50 kolom, 2.000 grup, dan 4.000 karakter per sel. XLSX maksimal 30 worksheet dengan minimal satu sheet terlihat, maksimal 150 entri arsip, 32 MiB dekompresi total dan 16 MiB per entri. Pisahkan sel gabungan dan salin hasil formula sebagai nilai. Sampel maksimal lima baris, tiga contoh grup, dan 50 masalah untuk tiap daftar error/peringatan.

Contoh isi file `referensi.csv`.

```csv
Voucher No,Memo,GL Code,DR,CR,Date
EX-001,Tagihan listrik dibayar tunai,6001,125000,,2026-10-10
EX-001,,1001,,125000,
```

Contoh nilai JSON untuk bagian teks `options`. Selama commit, gunakan pula bagian teks `expectedFingerprint` yang berisi string hex 64 karakter dari preview final.

```json
{
  "headerRow":1,"delimiter":",","numberFormat":"auto","dateFormat":"auto",
  "mapping":{"journal_code":0,"description":1,"account_code":2,"debit":3,"credit":4,"transaction_date":5}
}
```

Cuplikan `examples[0]` dari preview dan respons setelah commit berhasil.

```json
{
  "sourceJournalCode":"EX-001","transactionDate":"2026-10-10","description":"Tagihan listrik dibayar tunai",
  "lines":[
    {"accountId":5,"accountCode":"6001","debit":"125000.00","credit":"0.00"},
    {"accountId":1,"accountCode":"1001","debit":"0.00","credit":"125000.00"}
  ]
}
```

```json
{"inserted":1,"skipped":0,"inactiveDuplicates":0}
```

Isu baris/grup disajikan sebagai `{row,group,field,message}`, dengan `row` atau `group` yang dapat `null` bila tidak relevan. `422` dapat membawa `detail` string atau daftar isu. `409` dengan `detail.code=stale_preview` menyertakan `detail.message` dan `detail.preview` terbaru tanpa sampel. Jika percobaan sebelumnya sudah menyimpan data, preview baru akan menunjukkan duplikat. `PATCH /api/v1/journal-references/{reference_id}/status` menerima `{"status":"INACTIVE"}` atau `{"status":"ACTIVE"}`. Aktivasi ulang memeriksa akun yang masih layak dan benturan versi aktif pada cabang yang sama.

Mode ADMIN menampilkan metadata `sourceJournalCode`, `transactionDate`, `sourceFilename`, `sourceSheet`, `status`, cabang dan metadata audit. Deskripsi dan detail baris tersedia hanya untuk ACCOUNTANT di cabangnya. Detail membedakan `accountCode` historis dari `currentAccountCode` dan `currentAccountName`, serta `accountActive` dan `accountsValid`. Filter tanggal memakai `dateFrom` dan `dateTo`, pencarian memakai kode sumber atau nama file.

Saat menyusun usulan, agent menyaring referensi ACTIVE di cabang yang sama dengan kandidat akun aktif sesuai peran. Backend menyusun shortlist maksimal 20, dan memilih maksimal 3 contoh per transaksi dalam batas konteks 4.000 karakter, dengan maksimal 24 baris per contoh. Ranking memakai sinyal teks dan kecocokan akun. Contoh ditambahkan ke konteks pemanggilan planner yang sama. `reference_ids` adalah daftar ID dalam bentuk string yang dikirim ke planner pada hasil tersebut. Jika referensi kosong, dinonaktifkan, atau tidak cocok, alur tetap memakai CoA. Jumlah referensi aktif berbeda dari jumlah contoh yang digunakan pada suatu usulan.

## Katalog endpoint

**55 operasi aplikasi** menurut pasangan method + path. Empat rute dokumentasi FastAPI dijelaskan terpisah.

| Modul | Operasi |
|---|---:|
| Health | 1 |
| Auth | 4 |
| Users | 6 |
| Branches | 7 |
| Chart of Accounts | 8 |
| Journals | 7 |
| Opening Balance | 4 |
| Ledger | 2 |
| Reports | 2 |
| Dashboard | 3 |
| AI Agent | 6 |
| Referensi Jurnal | 5 |

Status sukses ditulis sesuai runtime. Pilih path untuk membuka detail operasi.

### Health

| Method | Path | Fungsi | Role | Scope | Status sukses |
|---|---|---|---|---|---|
| GET | [`/api/v1/health`](#op-get-health) | Status proses API | Publik | Global | 200 |

### Auth

| Method | Path | Fungsi | Role | Scope | Status sukses |
|---|---|---|---|---|---|
| POST | [`/api/v1/auth/login`](#op-post-auth-login) | Masuk dan buat sesi | Publik | Penugasan pengguna | 200 |
| GET | [`/api/v1/auth/session`](#op-get-auth-session) | Baca profil sesi aktif | Keduanya | Sesi sendiri | 200 |
| POST | [`/api/v1/auth/refresh`](#op-post-auth-refresh) | Rotasi token sesi | Refresh cookie | Sesi sendiri | 204 |
| POST | [`/api/v1/auth/logout`](#op-post-auth-logout) | Keluar dan cabut sesi | Publik | Sesi dari cookie | 204 |

### Users

| Method | Path | Fungsi | Role | Scope | Status sukses |
|---|---|---|---|---|---|
| GET | [`/api/v1/users`](#op-get-users) | Daftar pengguna | ADMIN | Global, filter cabang opsional | 200 |
| POST | [`/api/v1/users`](#op-post-users) | Buat akun akuntan | ADMIN | Cabang aktif yang ditugaskan | 201 |
| GET | [`/api/v1/users/{user_id}`](#op-get-users-user-id) | Detail pengguna | ADMIN | Global | 200 |
| PUT | [`/api/v1/users/{user_id}`](#op-put-users-user-id) | Ganti profil administratif | ADMIN | Global | 200 |
| PATCH | [`/api/v1/users/{user_id}/status`](#op-patch-users-user-id-status) | Aktifkan atau nonaktifkan akuntan | ADMIN | Global | 200 |
| POST | [`/api/v1/users/{user_id}/reset-password`](#op-post-users-user-id-reset-password) | Reset password akun akuntan | ADMIN | Global | 204 |

### Branches

| Method | Path | Fungsi | Role | Scope | Status sukses |
|---|---|---|---|---|---|
| GET | [`/api/v1/branches`](#op-get-branches) | Daftar cabang | ADMIN | Seluruh cabang | 200 |
| POST | [`/api/v1/branches`](#op-post-branches) | Tambah cabang | ADMIN | Global | 201 |
| GET | [`/api/v1/branches/{branch_id}`](#op-get-branches-branch-id) | Detail cabang | Keduanya | ID pada path | 200 |
| PUT | [`/api/v1/branches/{branch_id}`](#op-put-branches-branch-id) | Ganti data cabang | ADMIN | ID pada path | 200 |
| PATCH | [`/api/v1/branches/{branch_id}/status`](#op-patch-branches-branch-id-status) | Aktifkan atau nonaktifkan cabang | ADMIN | ID pada path | 200 |
| GET | [`/api/v1/branches/{branch_id}/accounting-config`](#op-get-branches-branch-id-accounting-config) | Baca konfigurasi akuntansi | Keduanya | ID pada path | 200 |
| PUT | [`/api/v1/branches/{branch_id}/accounting-config`](#op-put-branches-branch-id-accounting-config) | Ganti konfigurasi akuntansi | ACCOUNTANT | Cabang sendiri pada path | 200 |

### Chart of Accounts

| Method | Path | Fungsi | Role | Scope | Status sukses |
|---|---|---|---|---|---|
| POST | [`/api/v1/coa`](#op-post-coa) | Buat akun | ACCOUNTANT | Cabang sendiri | 201 |
| GET | [`/api/v1/coa`](#op-get-coa) | Daftar akun | Keduanya | Satu atau semua untuk admin | 200 |
| POST | [`/api/v1/coa/import`](#op-post-coa-import) | Impor akun CSV/XLSX | ACCOUNTANT | Cabang sendiri | 201 / 200 |
| GET | [`/api/v1/coa/options`](#op-get-coa-options) | Pilihan akun | Keduanya | Satu cabang | 200 |
| GET | [`/api/v1/coa/report-groups`](#op-get-coa-report-groups) | Pilihan Report Group | Keduanya | Global | 200 |
| GET | [`/api/v1/coa/{kode_akun}`](#op-get-coa-kode-akun) | Detail akun | Keduanya | Satu cabang | 200 |
| PUT | [`/api/v1/coa/{kode_akun}`](#op-put-coa-kode-akun) | Ubah akun | ACCOUNTANT | Cabang sendiri | 200 |
| DELETE | [`/api/v1/coa/{kode_akun}`](#op-delete-coa-kode-akun) | Hapus akun | ACCOUNTANT | Cabang sendiri | 204 |

### Journals

| Method | Path | Fungsi | Role | Scope | Status sukses |
|---|---|---|---|---|---|
| GET | [`/api/v1/journals`](#op-get-journals) | Daftar jurnal | Keduanya | Satu atau semua untuk admin | 200 |
| GET | [`/api/v1/journals/export`](#op-get-journals-export) | Ekspor data jurnal | Keduanya | Satu atau semua untuk admin | 200 |
| POST | [`/api/v1/journals/batch`](#op-post-journals-batch) | Simpan satu atau banyak draft umum | ACCOUNTANT | Cabang sendiri | 201 |
| GET | [`/api/v1/journals/{journal_id}`](#op-get-journals-journal-id) | Detail jurnal | Keduanya | Satu atau semua untuk admin | 200 |
| PUT | [`/api/v1/journals/{journal_id}`](#op-put-journals-journal-id) | Ganti draft umum | ACCOUNTANT | Cabang sendiri, pembuat | 200 |
| DELETE | [`/api/v1/journals/{journal_id}`](#op-delete-journals-journal-id) | Hapus draft umum | ACCOUNTANT | Cabang sendiri, pembuat | 204 |
| POST | [`/api/v1/journals/{journal_id}/post`](#op-post-journals-journal-id-post) | Posting jurnal umum | ACCOUNTANT | Cabang sendiri, pembuat | 200 |

### Opening Balance

| Method | Path | Fungsi | Role | Scope | Status sukses |
|---|---|---|---|---|---|
| GET | [`/api/v1/opening-balance`](#op-get-opening-balance) | Baca saldo awal cabang | Keduanya | Satu cabang | 200 |
| POST | [`/api/v1/opening-balance`](#op-post-opening-balance) | Inisialisasi draft saldo awal | ACCOUNTANT | Cabang sendiri | 201 |
| PUT | [`/api/v1/opening-balance/{journal_id}`](#op-put-opening-balance-journal-id) | Ganti draft saldo awal | ACCOUNTANT | Cabang sendiri | 200 |
| POST | [`/api/v1/opening-balance/{journal_id}/post`](#op-post-opening-balance-journal-id-post) | Posting saldo awal | ACCOUNTANT | Cabang sendiri | 200 |

### Ledger

| Method | Path | Fungsi | Role | Scope | Status sukses |
|---|---|---|---|---|---|
| GET | [`/api/v1/ledger`](#op-get-ledger) | Buku besar per akun | Keduanya | Satu cabang | 200 |
| GET | [`/api/v1/ledger/export`](#op-get-ledger-export) | Ekspor data buku besar | Keduanya | Satu cabang | 200 |

### Reports

| Method | Path | Fungsi | Role | Scope | Status sukses |
|---|---|---|---|---|---|
| GET | [`/api/v1/reports/profit-loss`](#op-get-reports-profit-loss) | Laporan laba rugi | Keduanya | Satu cabang | 200 |
| GET | [`/api/v1/reports/balance-sheet`](#op-get-reports-balance-sheet) | Laporan neraca | Keduanya | Satu cabang | 200 |

### Dashboard

| Method | Path | Fungsi | Role | Scope | Status sukses |
|---|---|---|---|---|---|
| GET | [`/api/v1/dashboard`](#op-get-dashboard) | Ringkasan dan aktivitas dashboard | Keduanya | Satu cabang | 200 |
| GET | [`/api/v1/dashboard/filters`](#op-get-dashboard-filters) | Pilihan periode, cabang dan kategori | Keduanya | Satu cabang | 200 |
| GET | [`/api/v1/dashboard/branches-summary`](#op-get-dashboard-branches-summary) | Ringkasan per cabang | ADMIN | Seluruh cabang | 200 |

### AI Agent

| Method | Path | Fungsi | Role | Scope | Status sukses |
|---|---|---|---|---|---|
| GET | [`/api/v1/ai-agent/models`](#op-get-ai-agent-models) | Katalog model AI | ACCOUNTANT | Cabang sendiri | 200 |
| POST | [`/api/v1/ai-agent/threads`](#op-post-ai-agent-threads) | Mulai thread dari deskripsi | ACCOUNTANT | Cabang sendiri, pemilik | 201 |
| GET | [`/api/v1/ai-agent/threads`](#op-get-ai-agent-threads) | Daftar thread sendiri | ACCOUNTANT | Cabang sendiri, pemilik | 200 |
| GET | [`/api/v1/ai-agent/threads/{thread_id}`](#op-get-ai-agent-threads-thread-id) | Ambil snapshot terkini | ACCOUNTANT | Cabang sendiri, pemilik | 200 |
| POST | [`/api/v1/ai-agent/threads/{thread_id}/actions`](#op-post-ai-agent-threads-thread-id-actions) | Klarifikasi, edit, kelola pembatalan, setujui atau ulangi | ACCOUNTANT | Cabang sendiri, pemilik | 200 |
| PATCH | [`/api/v1/ai-agent/threads/{thread_id}/model`](#op-patch-ai-agent-threads-thread-id-model) | Ganti model untuk pemrosesan selanjutnya | ACCOUNTANT | Cabang sendiri, pemilik | 200 |

### Referensi Jurnal

| Method | Path | Fungsi | Role | Scope | Status sukses |
|---|---|---|---|---|---|
| POST | [`/api/v1/journal-references/preview`](#op-post-journal-references-preview) | Baca file dan preview referensi | ACCOUNTANT | Cabang sendiri | 200 |
| POST | [`/api/v1/journal-references/import`](#op-post-journal-references-import) | Simpan hasil preview referensi | ACCOUNTANT | Cabang sendiri | 201 / 200 |
| GET | [`/api/v1/journal-references`](#op-get-journal-references) | Daftar referensi | Keduanya | Satu atau semua untuk admin | 200 |
| GET | [`/api/v1/journal-references/{reference_id}`](#op-get-journal-references-reference-id) | Detail referensi | ACCOUNTANT | Cabang sendiri | 200 |
| PATCH | [`/api/v1/journal-references/{reference_id}/status`](#op-patch-journal-references-reference-id-status) | Aktifkan atau nonaktifkan referensi | ACCOUNTANT | Cabang sendiri | 200 |

## Detail operasi

Nama model di bawah merujuk ke `components.schemas` dalam [snapshot OpenAPI](openapi.json). Contoh, aturan cabang, cookie, dan error lintas operasi dijelaskan di bagian sebelumnya. Di luar error khusus pada tiap operasi, validasi input dapat memberi `422`, sesi wajib yang tidak valid memberi `401`, dan role, Origin, header atau scope yang dilarang dapat memberi `403`.

### Operasi Health

<a id="op-get-health"></a>

#### `GET /api/v1/health`

Mengembalikan {"status":"ok"}. Readiness database dan provider tidak diperiksa. **Akses** Publik. **Scope** Global.
- Respons `200` dengan `application/json` dan bentuk `object`.

### Operasi Auth

<a id="op-post-auth-login"></a>

#### `POST /api/v1/auth/login`

Validasi email dan password, lalu kirim profil dan dua header Set-Cookie. **Akses** Publik. **Scope** Penugasan pengguna.
- Body `application/json` (wajib) memakai `LoginRequest`.
- Respons `200` dengan `application/json` dan bentuk `UserProfile`.
- Error khusus 401 kredensial/akun/cabang tidak sah, 429 pembatasan login.

<a id="op-get-auth-session"></a>

#### `GET /api/v1/auth/session`

Ambil profil dan cabang terkini dari access cookie. **Akses** Keduanya. **Scope** Sesi sendiri.
- Respons `200` dengan `application/json` dan bentuk `UserProfile`.

<a id="op-post-auth-refresh"></a>

#### `POST /api/v1/auth/refresh`

Kirim ulang dua cookie tanpa body respons. Request menggunakan refresh cookie. **Akses** Refresh cookie. **Scope** Sesi sendiri.
- Respons `204` tanpa body.
- Error khusus 401 refresh tidak sah, kedaluwarsa atau sudah dicabut.

<a id="op-post-auth-logout"></a>

#### `POST /api/v1/auth/logout`

Cabut sesi yang dapat diidentifikasi dan hapus kedua cookie. Ulangan tetap aman. **Akses** Publik. **Scope** Sesi dari cookie.
- Respons `204` tanpa body.

### Operasi Users

<a id="op-get-users"></a>

#### `GET /api/v1/users`

Filter nama/email, role, status dan branchId. Paginasi memakai pageSize. **Akses** ADMIN. **Scope** Global, filter cabang opsional.

- Parameter
  - `search` (query, string / null, opsional, maks. karakter 150)
  - `role` (query, ALL / ADMIN / ACCOUNTANT, opsional, default `"ALL"`)
  - `branchId` (query, integer / null, lihat aturan role dan scope)
  - `status` (query, ALL / ACTIVE / INACTIVE, opsional, default `"ALL"`)
  - `page` (query, integer, opsional, default `1`, min. 1)
  - `pageSize` (query, integer, opsional, default `10`, min. 1, maks. 100)
- Respons `200` dengan `application/json` dan bentuk `UserPage`.

<a id="op-post-users"></a>

#### `POST /api/v1/users`

Buat ACCOUNTANT aktif. Isi branchId dan password sesuai kebijakan. **Akses** ADMIN. **Scope** Cabang aktif yang ditugaskan.
- Body `application/json` (wajib) memakai `UserCreate`.
- Respons `201` dengan `application/json` dan bentuk `UserResponse`.
- Error khusus 409 role/cabang tujuan/email berkonflik, 422 password atau branchId tidak valid.

<a id="op-get-users-user-id"></a>

#### `GET /api/v1/users/{user_id}`

Kembalikan profil administratif dan penugasan cabang. **Akses** ADMIN. **Scope** Global.

- Parameter
  - `user_id` (path, integer, wajib, min. 1)
- Respons `200` dengan `application/json` dan bentuk `UserResponse`.
- Error khusus 404 pengguna tak ditemukan.

<a id="op-put-users-user-id"></a>

#### `PUT /api/v1/users/{user_id}`

Isi profil lengkap tanpa password. Pemindahan cabang mencabut sesi. **Akses** ADMIN. **Scope** Global.

- Parameter
  - `user_id` (path, integer, wajib, min. 1)
- Body `application/json` (wajib) memakai `UserUpdate`.
- Respons `200` dengan `application/json` dan bentuk `UserResponse`.
- Error khusus 404 pengguna tak ditemukan, 409 perubahan admin/role/email/pemindahan berkonflik, 422 data cabang tidak valid.

<a id="op-patch-users-user-id-status"></a>

#### `PATCH /api/v1/users/{user_id}/status`

Kirim ACTIVE atau INACTIVE. Nonaktif mencabut sesi target. **Akses** ADMIN. **Scope** Global.

- Parameter
  - `user_id` (path, integer, wajib, min. 1)
- Body `application/json` (wajib) memakai `UserStatusUpdate`.
- Respons `200` dengan `application/json` dan bentuk `UserResponse`.
- Error khusus 404 pengguna tak ditemukan, 409 perubahan status admin.

<a id="op-post-users-user-id-reset-password"></a>

#### `POST /api/v1/users/{user_id}/reset-password`

Kirim adminPassword, newPassword dan confirmPassword. Sesi target dicabut. Hormati Retry-After pada 429. **Akses** ADMIN. **Scope** Global.

- Parameter
  - `user_id` (path, integer, wajib, min. 1)
- Body `application/json` (wajib) memakai `UserPasswordReset`.
- Respons `204` tanpa body.
- Error khusus 403 reautentikasi gagal, 404 target tak ditemukan, 409 target bukan akuntan, 422 password tidak valid, 429 pembatasan percobaan, 500 penyimpanan.

### Operasi Branches

<a id="op-get-branches"></a>

#### `GET /api/v1/branches`

Filter nama/kode, status, dan halaman. Gunakan hasilnya untuk pemilih cabang admin. **Akses** ADMIN. **Scope** Seluruh cabang.

- Parameter
  - `search` (query, string / null, opsional, maks. karakter 100)
  - `status` (query, ALL / ACTIVE / INACTIVE, opsional, default `"ALL"`)
  - `page` (query, integer, opsional, default `1`, min. 1)
  - `pageSize` (query, integer, opsional, default `10`, min. 1, maks. 100)
- Respons `200` dengan `application/json` dan bentuk `BranchPage`.

<a id="op-post-branches"></a>

#### `POST /api/v1/branches`

Buat cabang aktif dengan konfigurasi akuntansi awal kosong. **Akses** ADMIN. **Scope** Global.
- Body `application/json` (wajib) memakai `BranchInput`.
- Respons `201` dengan `application/json` dan bentuk `BranchResponse`.
- Error khusus 409 kode terpakai.

<a id="op-get-branches-branch-id"></a>

#### `GET /api/v1/branches/{branch_id}`

ACCOUNTANT hanya melihat cabangnya dari path. **Akses** Keduanya. **Scope** ID pada path.

- Parameter
  - `branch_id` (path, integer, wajib, min. 1, maks. 9223372036854775807)
- Respons `200` dengan `application/json` dan bentuk `BranchResponse`.
- Error khusus 404 cabang tak ditemukan atau di luar cabang akuntan.

<a id="op-put-branches-branch-id"></a>

#### `PUT /api/v1/branches/{branch_id}`

Perbarui kode, nama dan alamat tanpa mengubah status. Alamat yang dihilangkan menjadi null. **Akses** ADMIN. **Scope** ID pada path.

- Parameter
  - `branch_id` (path, integer, wajib, min. 1, maks. 9223372036854775807)
- Body `application/json` (wajib) memakai `BranchInput`.
- Respons `200` dengan `application/json` dan bentuk `BranchResponse`.
- Error khusus 404 cabang tak ditemukan, 409 konflik kode.

<a id="op-patch-branches-branch-id-status"></a>

#### `PATCH /api/v1/branches/{branch_id}/status`

Kirim status boolean. Penonaktifan mencabut sesi akuntan pada cabang itu. **Akses** ADMIN. **Scope** ID pada path.

- Parameter
  - `branch_id` (path, integer, wajib, min. 1, maks. 9223372036854775807)
- Body `application/json` (wajib) memakai `BranchStatusUpdate`.
- Respons `200` dengan `application/json` dan bentuk `BranchResponse`.
- Error khusus 404 cabang tak ditemukan.

<a id="op-get-branches-branch-id-accounting-config"></a>

#### `GET /api/v1/branches/{branch_id}/accounting-config`

Baca mapping kas/bank jurnal, akun kas dashboard dan awal coverage. **Akses** Keduanya. **Scope** ID pada path.

- Parameter
  - `branch_id` (path, integer, wajib, min. 1, maks. 9223372036854775807)
- Respons `200` dengan `application/json` dan bentuk `AccountingConfig`.
- Error khusus 404 cabang tak ditemukan atau di luar cabang akuntan.

<a id="op-put-branches-branch-id-accounting-config"></a>

#### `PUT /api/v1/branches/{branch_id}/accounting-config`

Isi konfigurasi penuh. Respons membawa header X-Accounting-Config-Impact. **Akses** ACCOUNTANT. **Scope** Cabang sendiri pada path.

- Parameter
  - `branch_id` (path, integer, wajib, min. 1, maks. 9223372036854775807)
- Body `application/json` (wajib) memakai `AccountingConfig`.
- Respons `200` dengan `application/json` dan bentuk `AccountingConfig`.
- Error khusus 403 cabang di luar scope, 422 konfigurasi/akun tidak valid.

### Operasi Chart of Accounts

<a id="op-post-coa"></a>

#### `POST /api/v1/coa`

Kode unik per cabang. Pilih report_group yang cocok dengan kategori. **Akses** ACCOUNTANT. **Scope** Cabang sendiri.

- Parameter
  - `branchId` (query, string / null, lihat aturan role dan scope)
- Body `application/json` (wajib) memakai `AccountInput`.
- Respons `201` dengan `application/json` dan bentuk `AccountResponse`.
- Error khusus 409 kode sudah dipakai, 422 kategori/grup tidak valid.

<a id="op-get-coa"></a>

#### `GET /api/v1/coa`

Cari berdasarkan kode/nama, filter kategori/status/grup, urut kode akun. Filter grup BELUM_DIPETAKAN memilih nilai null. **Akses** Keduanya. **Scope** Satu atau semua untuk admin.

- Parameter
  - `branchId` (query, string / null, lihat aturan role dan scope)
  - `search` (query, string / null, opsional, maks. karakter 100)
  - `kategori_akun` (query, ASSET / LIABILITY / EQUITY / REVENUE / EXPENSE / null, opsional)
  - `report_group` (query, ASET_LANCAR / ASET_TIDAK_LANCAR / LIABILITAS_JANGKA_PENDEK / LIABILITAS_JANGKA_PANJANG / MODAL / SALDO_LABA / EKUITAS_LAIN / PENJUALAN / PENGHASILAN_OPERASIONAL_LAIN / PENGHASILAN_LAIN / HPP / BEBAN_OPERASIONAL / BEBAN_KEUANGAN / BEBAN_LAIN / BEBAN_PAJAK_PENGHASILAN / BELUM_DIPETAKAN / null, opsional)
  - `status` (query, ACTIVE / INACTIVE / null, opsional)
  - `page` (query, integer, opsional, default `1`, min. 1)
  - `page_size` (query, integer, opsional, default `10`, min. 1, maks. 100)
- Respons `200` dengan `application/json` dan bentuk `AccountPage`.
- Error khusus 404 cabang tak ditemukan.

<a id="op-post-coa-import"></a>

#### `POST /api/v1/coa/import`

201 bila ada akun baru, 200 bila semua dilewati. Unggah multipart bernama file. **Akses** ACCOUNTANT. **Scope** Cabang sendiri.

- Parameter
  - `branchId` (query, string / null, lihat aturan role dan scope)
- Body `multipart/form-data`. Field `file` wajib pada runtime, meski OpenAPI menandainya opsional.
- Respons `201 / 200` dengan `application/json` dan bentuk `AccountImportResponse`.
- Error khusus 409 baris konflik, 422 isi/format file tidak valid.

<a id="op-get-coa-options"></a>

#### `GET /api/v1/coa/options`

Tanpa pagination. Filter status default ACTIVE. Gunakan accountCode untuk input jurnal dan ledger. **Akses** Keduanya. **Scope** Satu cabang.

- Parameter
  - `status` (query, ACTIVE / INACTIVE, opsional, default `"ACTIVE"`)
  - `branchId` (query, string / null, lihat aturan role dan scope)
- Respons `200` dengan `application/json` dan bentuk `array<AccountOptionResponse>`.
- Error khusus 404 cabang tak ditemukan.

<a id="op-get-coa-report-groups"></a>

#### `GET /api/v1/coa/report-groups`

Kembalikan value, label dan kategori_akun. Filter kategori tersedia. **Akses** Keduanya. **Scope** Global.

- Parameter
  - `kategori_akun` (query, ASSET / LIABILITY / EQUITY / REVENUE / EXPENSE / null, opsional)
- Respons `200` dengan `application/json` dan bentuk `array<ReportGroupOption>`.

<a id="op-get-coa-kode-akun"></a>

#### `GET /api/v1/coa/{kode_akun}`

Lookup kode akun di cabang terpilih. **Akses** Keduanya. **Scope** Satu cabang.

- Parameter
  - `kode_akun` (path, string, wajib, min. karakter 1, maks. karakter 20)
  - `branchId` (query, string / null, lihat aturan role dan scope)
- Respons `200` dengan `application/json` dan bentuk `AccountResponse`.
- Error khusus 404 akun/cabang tak ditemukan.

<a id="op-put-coa-kode-akun"></a>

#### `PUT /api/v1/coa/{kode_akun}`

Kirim field AccountUpdate lengkap. Perubahan grup akun dengan jurnal POSTED memerlukan confirmReportGroupChange. **Akses** ACCOUNTANT. **Scope** Cabang sendiri.

- Parameter
  - `kode_akun` (path, string, wajib, min. karakter 1, maks. karakter 20)
  - `branchId` (query, string / null, lihat aturan role dan scope)
- Body `application/json` (wajib) memakai `AccountUpdate`.
- Respons `200` dengan `application/json` dan bentuk `AccountResponse`.
- Error khusus 404 akun tak ditemukan, 409 kode/aturan perubahan akun, 422 grup tak cocok.

<a id="op-delete-coa-kode-akun"></a>

#### `DELETE /api/v1/coa/{kode_akun}`

Untuk akun historis yang terpakai, ubah status bila perlu. **Akses** ACCOUNTANT. **Scope** Cabang sendiri.

- Parameter
  - `kode_akun` (path, string, wajib, min. karakter 1, maks. karakter 20)
  - `branchId` (query, string / null, lihat aturan role dan scope)
- Respons `204` tanpa body.
- Error khusus 404 akun tak ditemukan, 409 akun sedang direferensikan atau dikonfigurasi.

### Operasi Journals

<a id="op-get-journals"></a>

#### `GET /api/v1/journals`

Urut transactionDate dan ID menurun. Hitung draftCount/postedCount dengan filter lain tetap berlaku. **Akses** Keduanya. **Scope** Satu atau semua untuk admin.

- Parameter
  - `branchId` (query, string / null, lihat aturan role dan scope)
  - `search` (query, string / null, opsional, maks. karakter 100)
  - `date_from` (query, string date / null, opsional)
  - `date_to` (query, string date / null, opsional)
  - `status` (query, DRAFT / POSTED / null, opsional)
  - `source` (query, MANUAL / AI_AGENT / null, opsional)
  - `account_code` (query, string / null, opsional, maks. karakter 20)
  - `page` (query, integer, opsional, default `1`, min. 1)
  - `page_size` (query, integer, opsional, default `10`, min. 1, maks. 100)
- Respons `200` dengan `application/json` dan bentuk `JournalPage`.
- `postedTotalDebit` dan `postedTotalCredit` berisi string desimal dua digit pecahan untuk seluruh jurnal POSTED yang sesuai filter dan cakupan cabang, sebelum paginasi. Kedua nilai `"0.00"` jika tidak ada jurnal POSTED yang cocok.
- Error khusus 404 cabang tak ditemukan, 422 rentang tanggal terbalik.

<a id="op-get-journals-export"></a>

#### `GET /api/v1/journals/export`

Respons array JSON tanpa pagination. Parameter pagination diterima dan tidak membatasi hasil ekspor. **Akses** Keduanya. **Scope** Satu atau semua untuk admin.

- Parameter
  - `branchId` (query, string / null, lihat aturan role dan scope)
  - `search` (query, string / null, opsional, maks. karakter 100)
  - `date_from` (query, string date / null, opsional)
  - `date_to` (query, string date / null, opsional)
  - `status` (query, DRAFT / POSTED / null, opsional)
  - `source` (query, MANUAL / AI_AGENT / null, opsional)
  - `account_code` (query, string / null, opsional, maks. karakter 20)
  - `page` (query, integer, opsional, default `1`, min. 1)
  - `page_size` (query, integer, opsional, default `10`, min. 1, maks. 100)
- Respons `200` dengan `application/json` dan bentuk `array<JournalResponse>`.
- Error khusus 404 cabang tak ditemukan, 422 rentang tanggal terbalik.

<a id="op-post-journals-batch"></a>

#### `POST /api/v1/journals/batch`

Seluruh batch atomik. Kirim Idempotency-Key dan gunakan source MANUAL untuk input jurnal manual. **Akses** ACCOUNTANT. **Scope** Cabang sendiri.

- Parameter
  - `branchId` (query, string / null, lihat aturan role dan scope)
  - `Idempotency-Key` (header, string, wajib, min. karakter 1, maks. karakter 128)
- Body `application/json` (wajib) memakai `CreateJournalBatchRequest`.
- Respons `201` dengan `application/json` dan bentuk `CreateJournalBatchResponse`.
- Error khusus 409 benturan nomor/idempotensi, 422 jurnal/akun tidak valid.

<a id="op-get-journals-journal-id"></a>

#### `GET /api/v1/journals/{journal_id}`

Termasuk jenis, status, `createdBy`, `createdByName`, cabang, dan baris debit/kredit. **Akses** Keduanya. **Scope** Satu atau semua untuk admin.

- Parameter
  - `journal_id` (path, integer, wajib, min. 1)
  - `branchId` (query, string / null, lihat aturan role dan scope)
- Respons `200` dengan `application/json` dan bentuk `JournalResponse`.
- Error khusus 404 jurnal di luar scope atau tak ditemukan.

<a id="op-put-journals-journal-id"></a>

#### `PUT /api/v1/journals/{journal_id}`

Ganti data draft dan semua baris. Mode nomor mengikuti jurnal semula. **Akses** ACCOUNTANT. **Scope** Cabang sendiri, pembuat.

- Parameter
  - `journal_id` (path, integer, wajib, min. 1)
  - `branchId` (query, string / null, lihat aturan role dan scope)
- Body `application/json` (wajib) memakai `JournalDraftPayload`.
- Respons `200` dengan `application/json` dan bentuk `JournalResponse`.
- Error khusus 403 bukan pembuat, 404 jurnal tak ditemukan, 409 status/jenis/kode, 422 baris tidak valid.

<a id="op-delete-journals-journal-id"></a>

#### `DELETE /api/v1/journals/{journal_id}`

Hapus draft GENERAL dan detailnya. **Akses** ACCOUNTANT. **Scope** Cabang sendiri, pembuat.

- Parameter
  - `journal_id` (path, integer, wajib, min. 1)
  - `branchId` (query, string / null, lihat aturan role dan scope)
- Respons `204` tanpa body.
- Error khusus 403 bukan pembuat, 404 jurnal tak ditemukan, 409 status/jenis.

<a id="op-post-journals-journal-id-post"></a>

#### `POST /api/v1/journals/{journal_id}/post`

Validasi ulang sebelum posting. Pengulangan untuk jurnal yang sudah POSTED mengembalikan jurnal yang sama. **Akses** ACCOUNTANT. **Scope** Cabang sendiri, pembuat.

- Parameter
  - `journal_id` (path, integer, wajib, min. 1)
  - `branchId` (query, string / null, lihat aturan role dan scope)
- Respons `200` dengan `application/json` dan bentuk `JournalResponse`.
- Error khusus 403 bukan pembuat, 404 jurnal tak ditemukan, 409 jenis tidak sesuai, 422 detail/akun tidak valid.

### Operasi Opening Balance

<a id="op-get-opening-balance"></a>

#### `GET /api/v1/opening-balance`

Respons null bila cabang belum memiliki saldo awal. **Akses** Keduanya. **Scope** Satu cabang.

- Parameter
  - `branchId` (query, string / null, lihat aturan role dan scope)
- Respons `200` dengan `application/json` dan bentuk `OpeningBalanceResponse / null`.
- Error khusus 404 cabang tak ditemukan.

<a id="op-post-opening-balance"></a>

#### `POST /api/v1/opening-balance`

Buat satu DRAFT tipe OPENING untuk cabang. **Akses** ACCOUNTANT. **Scope** Cabang sendiri.

- Parameter
  - `branchId` (query, string / null, lihat aturan role dan scope)
- Body `application/json` (wajib) memakai `OpeningBalancePayload`.
- Respons `201` dengan `application/json` dan bentuk `OpeningBalanceResponse`.
- Error khusus 409 cabang sudah memiliki saldo awal, 422 akun/baris tidak valid.

<a id="op-put-opening-balance-journal-id"></a>

#### `PUT /api/v1/opening-balance/{journal_id}`

Ganti tanggal, deskripsi dan baris. Gunakan ID dari GET atau create saldo awal. **Akses** ACCOUNTANT. **Scope** Cabang sendiri.

- Parameter
  - `journal_id` (path, integer, wajib, min. 1)
  - `branchId` (query, string / null, lihat aturan role dan scope)
- Body `application/json` (wajib) memakai `OpeningBalancePayload`.
- Respons `200` dengan `application/json` dan bentuk `OpeningBalanceResponse`.
- Error khusus 404 ID di luar scope/jenis, 409 sudah POSTED, 422 akun/baris tidak valid.

<a id="op-post-opening-balance-journal-id-post"></a>

#### `POST /api/v1/opening-balance/{journal_id}/post`

Posting sesudah validasi ulang. Pengulangan pada saldo awal POSTED mengembalikan record yang sama. **Akses** ACCOUNTANT. **Scope** Cabang sendiri.

- Parameter
  - `journal_id` (path, integer, wajib, min. 1)
  - `branchId` (query, string / null, lihat aturan role dan scope)
- Respons `200` dengan `application/json` dan bentuk `OpeningBalanceResponse`.
- Error khusus 404 ID di luar scope/jenis, 422 akun/baris tidak valid.

### Operasi Ledger

<a id="op-get-ledger"></a>

#### `GET /api/v1/ledger`

Berikan accountCode dan dua tanggal. Ringkasan untuk seluruh periode, entri terpaginasikan. **Akses** Keduanya. **Scope** Satu cabang.

- Parameter
  - `branchId` (query, string / null, lihat aturan role dan scope)
  - `accountCode` (query, string, wajib, min. karakter 1, maks. karakter 20)
  - `dateFrom` (query, string date, wajib)
  - `dateTo` (query, string date, wajib)
  - `page` (query, integer, opsional, default `1`, min. 1)
  - `pageSize` (query, integer, opsional, default `25`, min. 1, maks. 100)
- Respons `200` dengan `application/json` dan bentuk `LedgerResponse`.
- Error khusus 404 akun/cabang tak ditemukan, 422 periode terbalik.

<a id="op-get-ledger-export"></a>

#### `GET /api/v1/ledger/export`

JSON berisi branch, account, period, summary, entries. Pagination tidak membatasi ekspor. **Akses** Keduanya. **Scope** Satu cabang.

- Parameter
  - `branchId` (query, string / null, lihat aturan role dan scope)
  - `accountCode` (query, string, wajib, min. karakter 1, maks. karakter 20)
  - `dateFrom` (query, string date, wajib)
  - `dateTo` (query, string date, wajib)
  - `page` (query, integer, opsional, default `1`, min. 1)
  - `pageSize` (query, integer, opsional, default `25`, min. 1, maks. 100)
- Respons `200` dengan `application/json` dan bentuk `LedgerExportResponse`.
- Error khusus 404 akun/cabang tak ditemukan, 422 periode terbalik.

### Operasi Reports

<a id="op-get-reports-profit-loss"></a>

#### `GET /api/v1/reports/profit-loss`

Tanggal inklusif. Lihat subtotal, profitBeforeTax dan mappingIncomplete. **Akses** Keduanya. **Scope** Satu cabang.

- Parameter
  - `branchId` (query, string / null, lihat aturan role dan scope)
  - `dateFrom` (query, string date, wajib)
  - `dateTo` (query, string date, wajib)
- Respons `200` dengan `application/json` dan bentuk `ProfitLossResponse`.
- Error khusus 404 cabang tak ditemukan, 409 integritas data, 422 periode terbalik.

<a id="op-get-reports-balance-sheet"></a>

#### `GET /api/v1/reports/balance-sheet`

Posisi kumulatif hingga asOf, termasuk saldo awal yang POSTED. **Akses** Keduanya. **Scope** Satu cabang.

- Parameter
  - `branchId` (query, string / null, lihat aturan role dan scope)
  - `asOf` (query, string date, wajib)
- Respons `200` dengan `application/json` dan bentuk `BalanceSheetResponse`.
- Error khusus 404 cabang tak ditemukan, 409 integritas data.

### Operasi Dashboard

<a id="op-get-dashboard"></a>

#### `GET /api/v1/dashboard`

Gunakan periode bulanan serta categoryId dari filters. Status widget dapat menjelaskan nilai null. **Akses** Keduanya. **Scope** Satu cabang.

- Parameter
  - `period` (query, string / null, opsional, pola `^[0-9]{4}-(0[1-9]|1[0-2])$`)
  - `branchId` (query, string / null, lihat aturan role dan scope)
  - `categoryId` (query, string, opsional, default `"all"`, min. karakter 1, maks. karakter 80)
  - `transactionLimit` (query, integer, opsional, default `5`, min. 1, maks. 20)
- Respons `200` dengan `application/json` dan bentuk `DashboardResponse`.
- Error khusus 404 cabang tak ditemukan, 409 integritas data, 422 periode/kategori/cabang tidak valid.

<a id="op-get-dashboard-filters"></a>

#### `GET /api/v1/dashboard/filters`

Admin memilih cabang melalui daftar cabang sebelum meminta filter dashboard. **Akses** Keduanya. **Scope** Satu cabang.

- Parameter
  - `branchId` (query, string / null, lihat aturan role dan scope)
- Respons `200` dengan `application/json` dan bentuk `DashboardFiltersResponse`.
- Error khusus 404 cabang tak ditemukan, 409 integritas data.

<a id="op-get-dashboard-branches-summary"></a>

#### `GET /api/v1/dashboard/branches-summary`

Kembalikan satu baris per cabang. Nilai coverage dan status tetap per cabang. **Akses** ADMIN. **Scope** Seluruh cabang.

- Parameter
  - `period` (query, string / null, opsional, pola `^[0-9]{4}-(0[1-9]|1[0-2])$`)
- Respons `200` dengan `application/json` dan bentuk `BranchesDashboardResponse`.
- Error khusus 409 integritas data, 422 periode tidak valid.

### Operasi AI Agent

<a id="op-get-ai-agent-models"></a>

#### `GET /api/v1/ai-agent/models`

Gunakan model_key yang tersedia untuk memilih model dan default_model_key untuk default. **Akses** ACCOUNTANT. **Scope** Cabang sendiri.

- Parameter
  - `branchId` (query, string / null, lihat aturan role dan scope)
- Respons `200` dengan `application/json` dan bentuk `ModelCatalogResponse`.

<a id="op-post-ai-agent-threads"></a>

#### `POST /api/v1/ai-agent/threads`

Satu pesan dapat memuat satu atau beberapa transaksi. Kembalikan snapshot setelah pemrosesan. **Akses** ACCOUNTANT. **Scope** Cabang sendiri, pemilik.

- Parameter
  - `branchId` (query, string / null, lihat aturan role dan scope)
- Body `application/json` (wajib) memakai `CreateThreadRequest`.
- Respons `201` berupa `ThreadSnapshot` JSON atau [`text/event-stream`](#progres-dengan-sse) sesuai header `Accept`.
- Error khusus 422 input/model, 503 provider/model, 504 timeout.

<a id="op-get-ai-agent-threads"></a>

#### `GET /api/v1/ai-agent/threads`

Kirim page/page_size saja. Runtime menolak branchId meskipun muncul di OpenAPI. **Akses** ACCOUNTANT. **Scope** Cabang sendiri, pemilik.

- Parameter
  - `page` (query, integer, opsional, default `1`, min. 1)
  - `page_size` (query, integer, opsional, default `10`, min. 1, maks. 100)
- Respons `200` dengan `application/json` dan bentuk `ThreadPage`.
- Error khusus 422 query tambahan, termasuk branchId.

<a id="op-get-ai-agent-threads-thread-id"></a>

#### `GET /api/v1/ai-agent/threads/{thread_id}`

Gunakan untuk reload, sesudah konflik versi, atau pemulihan setelah provider gagal. **Akses** ACCOUNTANT. **Scope** Cabang sendiri, pemilik.

- Parameter
  - `thread_id` (path, string uuid, wajib)
  - `branchId` (query, string / null, lihat aturan role dan scope)
- Respons `200` dengan `application/json` dan bentuk `ThreadSnapshot`.
- Error khusus 404 thread di luar scope atau tak ditemukan.

<a id="op-post-ai-agent-threads-thread-id-actions"></a>

#### `POST /api/v1/ai-agent/threads/{thread_id}/actions`

Kirim satu action JSON atau retry=true tanpa body. Aksi pembatalan dan pemulihan transaksi menerima daftar ID pada thread. Approval menyimpan usulan aktif sebagai DRAFT. **Akses** ACCOUNTANT. **Scope** Cabang sendiri, pemilik.

- Parameter
  - `thread_id` (path, string uuid, wajib)
  - `retry` (query, boolean, opsional, default `false`)
  - `branchId` (query, string / null, lihat aturan role dan scope)
- Body `application/json` memakai salah satu dari `ClarifyAction`, `EditAction`, `ApproveAction`, `CancelAction`, `CancelTransactionAction` atau `RestoreTransactionAction`. Kosong untuk retry.
- Respons `200` berupa `ThreadSnapshot` JSON atau [`text/event-stream`](#progres-dengan-sse) sesuai header `Accept`.
- Error khusus 404 thread atau target aksi terstruktur tak ditemukan, 409 versi/status/konkurensi, 422 aksi/koreksi, 503 provider, 504 timeout.

<a id="op-patch-ai-agent-threads-thread-id-model"></a>

#### `PATCH /api/v1/ai-agent/threads/{thread_id}/model`

Ganti model pada thread yang masih dapat diedit. Versi usulan tidak berubah. **Akses** ACCOUNTANT. **Scope** Cabang sendiri, pemilik.

- Parameter
  - `thread_id` (path, string uuid, wajib)
  - `branchId` (query, string / null, lihat aturan role dan scope)
- Body `application/json` (wajib) memakai `UpdateThreadModelRequest`.
- Respons `200` dengan `application/json` dan bentuk `ThreadModelResponse`.
- Error khusus 404 thread tak ditemukan, 409 status thread, 422 model tidak dikenal, 503 model tidak tersedia.

### Operasi Referensi Jurnal

<a id="op-post-journal-references-preview"></a>

#### `POST /api/v1/journal-references/preview`

Preview dapat berisi errors atau fingerprint null. Tanpa menyimpan referensi. **Akses** ACCOUNTANT. **Scope** Cabang sendiri.

- Parameter
  - `branchId` (query, string / null, lihat aturan role dan scope)
- Body `multipart/form-data` dengan `file` (wajib), `options` (opsional).
- Respons `200` dengan `application/json` dan bentuk `ImportPreview`.
- Error khusus 413 batas upload/file, 422 multipart/format/opsi tidak valid.

<a id="op-post-journal-references-import"></a>

#### `POST /api/v1/journal-references/import`

Unggah ulang file, options JSON dan fingerprint. 201 jika ada data baru, 200 jika semuanya duplikat. **Akses** ACCOUNTANT. **Scope** Cabang sendiri.

- Parameter
  - `branchId` (query, string / null, lihat aturan role dan scope)
- Body `multipart/form-data` dengan `file` (wajib), `options` (wajib), `expectedFingerprint` (wajib).
- Respons `201 / 200` dengan `application/json` dan bentuk `ImportResult`.
- Error khusus 409 stale_preview, 413 batas upload/file, 422 validasi file/grup.

<a id="op-get-journal-references"></a>

#### `GET /api/v1/journal-references`

Admin mendapat metadata. Akuntan mendapat ringkasan dengan deskripsi. Filter status, kode/nama file, dan tanggal. **Akses** Keduanya. **Scope** Satu atau semua untuk admin.

- Parameter
  - `branchId` (query, string / null, lihat aturan role dan scope)
  - `search` (query, string / null, opsional, maks. karakter 100)
  - `status` (query, ACTIVE / INACTIVE / null, opsional)
  - `dateFrom` (query, string date / null, opsional)
  - `dateTo` (query, string date / null, opsional)
  - `page` (query, integer, opsional, default `1`, min. 1, maks. 100000)
  - `pageSize` (query, integer, opsional, default `20`, min. 1, maks. 100)
- Respons `200` dengan `application/json` dan bentuk `ReferencePage`.
- Error khusus 404 cabang tak ditemukan, 422 rentang tanggal terbalik.

<a id="op-get-journal-references-reference-id"></a>

#### `GET /api/v1/journal-references/{reference_id}`

Baca baris referensi serta kode/nama/status akun terkini. **Akses** ACCOUNTANT. **Scope** Cabang sendiri.

- Parameter
  - `reference_id` (path, integer, wajib, min. 1, maks. 9223372036854775807)
  - `branchId` (query, string / null, lihat aturan role dan scope)
- Respons `200` dengan `application/json` dan bentuk `ReferenceDetail`.
- Error khusus 404 referensi di luar scope atau tak ditemukan.

<a id="op-patch-journal-references-reference-id-status"></a>

#### `PATCH /api/v1/journal-references/{reference_id}/status`

Ubah status dengan ACTIVE atau INACTIVE. Riwayat referensi tetap tersimpan. **Akses** ACCOUNTANT. **Scope** Cabang sendiri.

- Parameter
  - `reference_id` (path, integer, wajib, min. 1, maks. 9223372036854775807)
  - `branchId` (query, string / null, lihat aturan role dan scope)
- Body `application/json` (wajib) memakai `StatusUpdate`.
- Respons `200` dengan `application/json` dan bentuk `ReferenceDetail`.
- Error khusus 404 referensi tak ditemukan, 409 konflik atau akun tidak lagi layak.

## Perubahan kontrak dan dampak UI

Perbandingan memakai source React/TypeScript pada monorepo saat audit. Status di bawah menggambarkan kecocokan adapter yang dibaca terhadap backend yang telah diuji.

| Fitur/halaman | Perubahan kontrak terverifikasi | Dampak UI/UX | Status |
|---|---|---|---|
| Tahap 01 · Auth | Profil `nama` dan status boolean ditambah `branchId` dan `branch`. Login/refresh/logout memakai cookie dan mutasi memerlukan header CSRF. | Pertahankan mekanisme cookie yang sudah dipakai `src/lib/http.ts`. Simpan penugasan cabang dari payload sesi agar navigasi bisa memakai scope. | Cookie dan header sudah dipakai. Adapter `AuthUserResponse` belum membawa cabang. |
| Tahap 01–02 · Users | Tambah/ubah akuntan memakai `branchId`. Tambah akun hanya untuk ACCOUNTANT, ada reset admin dengan konfirmasi dan reautentikasi. Ubah role/status/email terlarang atau cabang bermasalah memberi `409` sesuai aksi. | Isi cabang aktif, pisahkan reset dari edit, tangani pemindahan yang tertunda serta sesi yang dicabut. | `features/users/types/user.types.ts` belum memiliki penugasan cabang. Adapter belum memanggil reset password. |
| Tahap 02 · Branches dan akses | `GET /branches` untuk ADMIN. Branch detail dan accounting config memakai ID di path. Admin baca akuntansi, ACCOUNTANT menulis pada cabang sendiri. | Jadikan pilihan cabang bagian dari navigasi admin. Kaitkan data dan aksi dengan role, cabang, dan pemilik bila diperlukan. | Modul pengelolaan cabang dan konfigurasi belum tampak di frontend yang ditinjau. |
| Tahap 02–03 · CoA | `accountId` stabil, kode lokal cabang, `report_group` wajib saat menulis, dropdown dari `/coa/report-groups`. | Tambahkan grup pada form, filter akun belum dipetakan, validasi header impor, dan dialog konfirmasi dampak historis. | Adapter `features/coa/api/coa.api.ts` belum mengirim `report_group` dan konfirmasi. |
| Tahap 02 · Jurnal dan saldo awal | Jurnal menambah identitas cabang dan akun. POST draft melalui batch, posting per ID. Saldo awal tunggal per cabang. Admin memilih satu cabang untuk read saldo awal. | Bedakan draft dan posted, update aksi berdasarkan role/pemilik, gunakan scope saat lookup akun, dan tampilkan `null` sebagai belum ada saldo awal. | Adapter jurnal sudah memakai batch dan mengubah ekspor JSON menjadi CSV, tetapi filter cabang belum diteruskan. |
| Tahap 02 · Ledger | Admin wajib `branchId`, kode akun dan tanggal. `branch` pada hasil, running balance dan ekspor JSON. | Pilih cabang sebelum memuat daftar akun/ledger admin. CSV tetap dibuat di frontend. | Adapter `features/ledger/api/ledger.api.ts` belum mengirim `branchId`. |
| Tahap 03 · Laporan keuangan | Satu cabang per laporan. Grup yang tampil berasal dari `subtotals`. Baris Saldo Akun Nonaktif memiliki `accountCode: null`. | Tampilkan subtotal, nominal bertanda, dan status pemetaan dari backend. Bedakan nilai kosong dari nol. | Adapter sudah mengirim cabang dan membaca `profitBeforeTax`. Ikuti perubahan tipe, tampilan, dan ekspor di [panduan frontend](../API_REPORTS.md). |
| Tahap 02–03 · Dashboard | Admin perlu ID cabang pada dashboard dan filter. Ringkasan admin ada di `/dashboard/branches-summary`. | Ambil daftar cabang sebelum mengambil filter/halaman detail. Pakai status coverage dan mapping pada setiap widget. | `features/dashboard/pages/Dashboard.tsx` mengambil filter tanpa cabang dan memulai dengan `all`. Tipe respons detail masih membatasi nilai `branchId` sebagai `all`. |
| Tahap 04 dan 08 · AI Agent | Revisi teks, pembatalan dan pemulihan dapat dilakukan pada thread aktif yang sama. Approval menyimpan transaksi aktif saja. | Tampilkan status `CANCELLED` per transaksi, tombol untuk membatalkan atau memulihkan target, dan ringkasan aktif dari snapshot. Gunakan `saved_journals` untuk menunjukkan item yang tersimpan. | Composer saat ini sudah mengirim `clarify` ke thread aktif. Adapter belum memetakan status transaksi `CANCELLED` dan belum memakai `transaction_summary`. |
| Tahap 05 · Referensi Jurnal | Preview, commit dengan fingerprint, metadata/filter, detail dan status. AI menyediakan `reference_ids` per transaksi. | Sediakan daftar dan filter, upload/mapping/preview, konfirmasi impor, konflik dan duplikat, serta detail dan toggle status khusus akuntan. Admin hanya melihat metadata. Jika UI menampilkan penggunaan referensi di thread, gunakan `reference_ids`. | Modul referensi dan field `reference_ids` belum terlihat pada kontrak frontend yang ditinjau. |

## Verifikasi dan batasan deployment

| Pemeriksaan | Hasil |
|---|---|
| Inventaris route | 55 pasangan method + path pada aplikasi, katalog Markdown dan OpenAPI. ID operasi unik. Route statis seperti `/coa/options`, `/coa/report-groups` dan `/journals/export` diverifikasi runtime. |
| Migrasi MySQL uji | Upgrade dari database kosong hingga `06bf43e1a2c8`. Urutan PRD mencakup marker admin `a18e30c79f42`, persiapan Panarama `b62c1f30e874`, aktivasi cabang `c04d2aa93f71`, Report Group `d39f5c27aa18` dan tabel referensi `06bf43e1a2c8`. |
| Kontrak runtime | 105 pemeriksaan HTTP dengan TestClient, dua cabang sintetis di MySQL 8.0.36, dan provider AI tiruan. Seluruh 55 operasi memberi respons sukses pada skenario yang sesuai. Cakupan mencakup autentikasi, revoke sesi, role dan scope, CoA, mutasi saldo, jurnal POSTED, ekspor JSON, laporan, dashboard, approval/retry AI, dan preview/commit/duplikat referensi. |
| Regresi | 148 lulus, 4 skipped. Dua skip adalah pengujian provider nyata yang opt-in. Skenario lock impor yang skip pada SQLite lulus pada varian MySQL. Skenario snapshot dan DECIMAL Dashboard yang skip pada SQLite diuji ulang dengan MySQL. Seluruh 8 tes Dashboard pada MySQL lulus. |
| Regresi Tahap 08 | 162 lulus, 0 gagal, 4 skipped pada run utama. Dua skenario SQLite tersebut tercakup di MySQL. Provider live tetap opt-in. Rincian skenario pembatalan dan rekonsiliasi tersedia di [audit Tahap 08](../../AUDIT_BACKEND_AI_AGENT_TRANSACTION_CANCELLATION.md). |
| OpenAPI dan contoh | JSON valid, referensi lokal dapat di-resolve, isi cocok dengan `app.openapi()`, contoh JSON dapat diparse, dan pemeriksaan artefak tidak menemukan nilai kredensial atau path pribadi. |

Rute framework `GET` dan `HEAD` pada `/openapi.json`, `/docs`, `/docs/oauth2-redirect`, serta `/redoc` berjalan di luar katalog aplikasi. Swagger UI dan ReDoc dapat dipakai pada lingkungan development. CORS middleware menangani preflight `OPTIONS`. Snapshot dapat diimpor ke alat yang mendukung OpenAPI 3.1.0. Untuk regenerasi dari direktori backend pada konfigurasi development, jalankan perintah berikut.

```powershell
.\.venv\Scripts\python.exe -c "import json; from pathlib import Path; from app.main import app; Path('docs/api/openapi.json').write_text(json.dumps(app.openapi(), ensure_ascii=False, indent=2) + chr(10), encoding='utf-8')"
```

Perbedaan yang perlu perhatian saat memakai snapshot atau menyiapkan deployment.

- **Migrasi Tahap 05.** Database tujuan `panarama_db` terverifikasi pada `06bf43e1a2c8` setelah upgrade dari skema kosong. Tabel `journal_references`, foreign key ke cabang dan pengguna, serta indeks unik konten per cabang sudah tersedia. Jalur usulan AI tetap memiliki fallback CoA pada kondisi referensi tidak tersedia yang ditangani service.
- **Query daftar thread.** OpenAPI menampilkan `branchId` melalui dependency. Runtime GET `/api/v1/ai-agent/threads` memberi `422 extra_forbidden` jika parameter itu dikirim. Gunakan scope dari sesi dan kirim hanya `page` dan `page_size`.
- **Metadata OpenAPI.** Pembacaan cookie dan pemeriksaan Origin/header dilakukan pada runtime. Snapshot belum memiliki `securitySchemes` untuk mekanisme tersebut. Sebagian respons error dan header runtime juga belum tercantum. Impor CoA pada runtime pernah mengembalikan `201` dan `200`. Impor referensi mengembalikan `201` dan juga `200` untuk hasil tanpa insert. Kontrak runtime dijelaskan pada dokumen ini.
- **Asal jurnal AI.** `POST /api/v1/journals/batch` memvalidasi role, cabang dan isi jurnal. Label `source` dari batch tidak terikat ke approval thread oleh route umum tersebut. Gunakan `source=MANUAL` untuk input manual dan aksi `approve` pada thread milik pengguna untuk alur AI. Jika label sumber akan dipakai sebagai bukti audit persetujuan, diperlukan validasi server atas keterkaitannya dengan approval thread.
- **Operasi yang belum tersedia.** Pembuatan satu jurnal memakai batch dengan satu item. Posting memakai ID satu per request. Ekspor jurnal dan ledger berupa JSON, sementara laporan menyediakan API data. Operasi hapus Users/Branches, hapus/reset saldo awal, hapus massal/statistik khusus referensi, dan endpoint konsolidasi keuangan lintas cabang belum tersedia.
- **Batas verifikasi.** Uji migrasi, transaksi, dan respons AI memakai data sintetis. Provider live, performa produksi dan migrasi pada database tujuan baru masih perlu verifikasi pada lingkungannya.

Sumber perilaku meliputi [registrasi API](../../app/api/v1/api.py), [scope cabang](../../app/middleware/branch_scope.py), [registry Report Group](../../app/core/report_groups.py), [service jurnal](../../app/services/journals/service.py), [service laporan](../../app/services/reports/service.py), [AI Agent](../../app/services/ai_agent/service.py), [impor referensi](../../app/services/journal_references/service.py) dan [suite backend](../../tests).
