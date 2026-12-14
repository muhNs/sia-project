# Implementasi impor CoA dan ekspor Buku Besar

## Kontrak backend yang digunakan

Rute sudah dicocokkan dengan dokumentasi integrasi serta router, controller, dan schema backend aktif. Base URL frontend sudah memuat `/api/v1`, sehingga client hanya menambahkan path fitur berikut.

| Operasi | Path relatif | Input | Respons dan izin |
| --- | --- | --- | --- |
| Impor CoA | `POST /coa/import` | `FormData` dengan satu field `file`, ekstensi `.csv` atau `.xlsx` | `201` atau `200`: `{ created, skipped }`; ADMIN / ACCOUNTANT |
| Ekspor Buku Besar | `GET /ledger/export` | `account_code`, `date_from`, `date_to` | JSON camelCase `{ account, period, summary, entries }`; ADMIN / ACCOUNTANT |
| Opsi akun Buku Besar | `GET /coa/options` | `status=ACTIVE` dan `status=INACTIVE` | Menggunakan `accountCode` sebagai nilai pemilih, bukan ID akun |

Semua permintaan memakai Axios terautentikasi yang sudah tersedia, termasuk `withCredentials: true` dan pembaruan sesi otomatis. Client menambahkan `X-Requested-With: XMLHttpRequest` pada POST. Impor menonaktifkan header Content-Type bawaan Axios untuk membiarkan browser membuat multipart boundary.

Periode bersifat inklusif dan berformat `YYYY-MM-DD`. Ekspor tidak mengirim `page` atau `page_size`. Backend menentukan urutan, saldo awal, nominal, dan posisi saldo. Frontend tidak menambahkan ulang baris saldo awal atau menghitung ulang nominal.

## Perilaku antarmuka

- **CoA:** tombol Impor Akun berada di sebelah Tambah Akun, dengan izin yang sama. Dialog memakai komponen Modal native aplikasi. Format file diperiksa sebelum dikirim; validasi isi tetap dilakukan backend. Error `422` dan `409` menampilkan baris, field, dan pesan. File tetap dipilih setelah gagal. Selama impor, pengiriman ulang dan penutupan dialog dicegah; setelah berhasil, jumlah ditambahkan/dilewati ditampilkan dan daftar dimuat ulang. Filter dipertahankan, dan halaman dikoreksi jika jumlah halaman berubah.
- **Buku Besar:** filter langsung diterapkan ketika akun/tanggal berubah. Ekspor aktif setelah data untuk akun dan periode valid tersedia. Request menangkap filter saat tombol ditekan, lalu mengambil semua entri dari endpoint ekspor. Hasil kosong menampilkan “Tidak ada transaksi untuk diekspor” tanpa memulai unduhan. Error memulihkan tombol untuk percobaan ulang.
- **CSV:** sembilan kolom sesuai PRD, UTF-8 dengan BOM, pemisah koma, CRLF, kutipan ganda yang di-escape. Kode akun diberi awalan apostrof agar nol awal tetap terbaca sebagai teks. Teks yang berpotensi menjadi formula dinetralkan, termasuk awalan whitespace/control. Nominal memakai string API secara langsung, termasuk angka melampaui presisi aman Number. Posisi saldo `null` menjadi sel kosong. Nama file: `buku-besar_<kode>_<tanggal-awal>_<tanggal-akhir>.csv`.
- **Jurnal:** helper CSV dan unduhan diekstrak untuk dipakai bersama. Kolom dan format ekspor Jurnal dipertahankan; deteksi formula juga mencakup awalan whitespace/control.

## Berkas yang ditambahkan atau diubah untuk fitur ini

| Area | Berkas |
| --- | --- |
| Impor CoA | [API](../src/features/coa/api/coa.api.ts), [tipe](../src/features/coa/types/coa.types.ts), [validasi/error impor](../src/features/coa/coa.import.ts), [dialog impor](../src/features/coa/components/AccountImportModal.tsx), [halaman](../src/features/coa/pages/CoAPage.tsx), [refresh/pagination](../src/features/coa/hooks/useAccounts.ts) |
| Ekspor Buku Besar | [API](../src/features/ledger/api/ledger.api.ts), [tipe](../src/features/ledger/types/ledger.types.ts), [validasi filter](../src/features/ledger/ledger.validation.ts), [serializer/nama file](../src/features/ledger/ledger.export.ts), [halaman](../src/features/ledger/pages/LedgerPage.tsx) |
| Komponen/utilitas bersama | [Modal](../src/components/ui/Modal.tsx), [CSV dan unduhan](../src/shared/csv.ts) |
| Integrasi Jurnal | [API/serializer](../src/features/journals/api/journal.api.ts), [halaman/unduhan](../src/features/journals/pages/JournalListPage.tsx) |
| Verifikasi | [Tes kontrak dan CSV](../tests/coa-ledger.test.mjs), dokumen ini |

Workspace sudah memiliki perubahan lain sebelum pekerjaan ini. Daftar di atas hanya mencatat berkas yang disentuh untuk fitur impor/ekspor; perubahan sebelumnya dipertahankan.

## Verifikasi

- `npm run build`: lulus (TypeScript dan Vite produksi).
- `npm run lint`: lulus.
- `node --test tests/*.test.mjs`: 21 tes lulus, termasuk 11 tes impor/ekspor serta regresi serializer Jurnal dan 10 tes AI agent yang sudah ada.
- Uji browser dengan adapter Axios simulasi: fokus awal ke input file; ekstensi salah; error `422`/`409`; file bertahan setelah gagal; pengiriman ganda dicegah; dialog tetap terbuka saat proses; sukses dan unggahan ulang; pencarian/kategori/status bertahan; halaman 2 dikoreksi menjadi halaman 1 setelah total berubah.
- Uji browser Buku Besar dengan adapter simulasi: tombol nonaktif sebelum akun diterapkan; ekspor dari halaman 2 tetap berisi 52 entri ditambah header; pergantian akun/periode mengubah parameter dan nama file; kutipan/deskripsi dan nominal besar tetap utuh; hasil kosong tanpa unduhan tambahan; error `503` dapat dicoba ulang; pengiriman ganda dicegah.

Backend lokal `http://localhost:8000` tidak merespons pemeriksaan koneksi (timeout). Karena itu, login/cookie/CORS aktual, parsing CSV/XLSX oleh backend, atomisitas database, dan jumlah akun/transaksi pada database nyata belum dapat diverifikasi menyeluruh. Tes API memakai client dan interceptor asli dengan adapter HTTP simulasi; uji browser tidak menulis data ke backend.

Untuk uji integrasi nyata, nyalakan backend dengan origin frontend yang diizinkan, login sebagai ADMIN/ACCOUNTANT, lalu unggah file valid, unggah ulang file identik, periksa file konflik, dan bandingkan ekspor akun/periode bertransaksi banyak dengan semua halaman Buku Besar.
