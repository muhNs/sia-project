# Frontend Tahap 07

## Menjalankan aplikasi

Jalankan dari folder `frontend`.

```powershell
npm ci
npm run dev
```

Untuk integrasi, atur `VITE_USE_MOCK_API=false` dan arahkan `VITE_API_BASE_URL` di `.env` ke backend test, misalnya `http://localhost:8000/api/v1`. Gunakan origin Vite yang diizinkan konfigurasi backend. Siapkan admin dengan mekanisme backend pada database test, lalu buat cabang, tugaskan akuntan, dan isi CoA. Mode simulasi hanya dapat diaktifkan dalam mode development dan ditandai di header.

## Akses dan scope cabang

| Halaman | Admin | Akuntan |
|---|---|---|
| `/dashboard` | Ringkasan Semua Cabang atau detail satu cabang | Detail cabang sendiri |
| `/users` | Buat akun akuntan, penugasan cabang, status, dan reset password | Akses ditolak |
| `/branches` | Kelola master cabang dan lihat konfigurasi | Lihat Cabang Saya dan ubah konfigurasi sendiri |
| `/coa` | Baca semua/satu cabang dan lihat detail dengan ID cabang akun | Kelola CoA, Report Group, dan impor |
| `/journals`, `/journals/create` | Baca dan ekspor. Route buat ditolak | Buat draft. Edit, hapus, dan posting hanya draft GENERAL milik sendiri |
| `/saldo-awal` | Baca setelah memilih cabang | Simpan draft dan posting sebagai dua aksi terpisah |
| `/ledger`, `/laporan/neraca`, `/laporan/laba-rugi` | Baca dan ekspor setelah memilih cabang | Baca dan ekspor cabang sendiri |
| `/ai-agent` | Akses ditolak | Thread milik sendiri, revisi, edit, dan persetujuan draft |
| `/journal-references` | Metadata daftar semua/satu cabang | Daftar, detail, impor, dan pengaturan status cabang sendiri |
| `/laporan/arus-kas` | Pesan laporan belum tersedia | Pesan laporan belum tersedia |

Pilihan cabang admin berlaku selama sesi UI. Halaman yang memerlukan satu cabang menunggu pilihan sebelum mengirim request. Akuntan mengikuti cabang dari profil sesi dan request memakai scope yang ditentukan backend. Saat cabang berubah, komponen yang bergantung pada cabang dimuat ulang dan request lama yang masih bisa dibatalkan dihentikan.

## Kontrak dan keputusan implementasi

- Scope dan casing diverifikasi terhadap [REST API Tahap 06](../../backend/docs/api/REST_API.md) dan [OpenAPI](../../backend/docs/api/openapi.json). Backend lokal mempublikasikan 55 operasi saat diuji.
- Buku Besar memakai `accountCode`, `dateFrom`, `dateTo` dan `pageSize`. Jurnal tetap memakai `account_code`, `date_from`, `date_to` dan `page_size`. Daftar referensi menghilangkan parameter `status` saat filter Semua status.
- Laporan memakai subtotals dan nilai agregat server. Nominal besar dipertahankan dalam string desimal atau satuan sen dengan BigInt. Nilai kosong mengikuti respons dan peringatan pemetaan ikut diekspor. Export PDF membuka dialog cetak browser untuk memilih Simpan sebagai PDF.
- Jurnal manual memakai sumber `MANUAL`. AI menyimpan draft melalui persetujuan versi thread. Kontrak backend saat ini belum mengikat label sumber pada batch dengan bukti persetujuan thread. Kolom sumber pada daftar atau CSV belum menjadi bukti audit independen.
- Impor referensi memasangkan file, pemetaan dan fingerprint dari preview. Jika hasil commit tidak pasti atau fingerprint berubah, UI mengembalikan pengguna ke preview sebelum percobaan berikutnya.

## Verifikasi

```powershell
npm run build
npm run lint
node --test tests/*.test.mjs
```

Build, TypeScript, lint, dan 21 tes frontend lulus. Tes frontend mencakup kontrak AI, impor CoA, parameter ledger, dan ekspor CSV termasuk angka di atas batas aman Number.

Untuk menjalankan suite backend, gunakan environment Python backend dengan pytest dan jalankan `python -m pytest -q tests` dari folder `backend`. Pengujian dengan database fixture menghasilkan **116 lulus, 36 dilewati**. Pengujian opt-in MySQL dan provider nyata belum diaktifkan.

Browser Chromium diuji dengan FastAPI lokal, SQLite sementara, dua cabang dengan kode akun yang sama, dan respons AI sintetis dari fixture backend. Skenario mencakup refresh cookie saat request paralel, pembatasan direct URL, pemilihan scope ledger, reset password 204, konfigurasi cabang, pembuatan CoA, posting saldo awal dan jurnal, tampilan laporan serta CSV dan pemanggilan dialog cetak, revisi batch AI pada thread yang sama, persetujuan draft, dan impor CSV referensi dari pemetaan hingga daftar/detail. Uji tambahan memeriksa metadata referensi admin, pembuatan dan perubahan status cabang, penyimpanan saldo awal yang tetap DRAFT, serta ukuran A4 dokumen cetak di Chromium. Pemeriksaan responsif mencakup 10 halaman pada masing-masing lebar 360, 390, 768, 1280, dan 1440 px. Data yang dipakai seluruhnya sintetis.

### Tangkapan layar

| Alur | Bukti |
|---|---|
| Dashboard | [Admin](../shots/stage-07/01-dashboard-admin.png) · [Akuntan](../shots/stage-07/02-dashboard-akuntan.png) |
| Cabang dan pengguna | [Manajemen Cabang](../shots/stage-07/03-manajemen-cabang.png) · [Cabang Saya](../shots/stage-07/06-cabang-saya.png) · [Pengguna](../shots/stage-07/04-pengguna.png) · [Reset password](../shots/stage-07/05-reset-password.png) |
| CoA dan laporan | [Report Group](../shots/stage-07/07-coa-report-group.png) · [Laba Rugi](../shots/stage-07/08-laba-rugi.png) · [Neraca](../shots/stage-07/09-neraca.png) |
| Revisi AI | [Sebelum](../shots/stage-07/10-ai-review-sebelum.png) · [Sesudah](../shots/stage-07/11-ai-review-sesudah.png) |
| Referensi Jurnal | [Pemetaan](../shots/stage-07/12-referensi-pemetaan.png) · [Preview](../shots/stage-07/13-referensi-preview.png) · [Daftar](../shots/stage-07/14-referensi-daftar.png) · [Daftar 360 px](../shots/stage-07/15-referensi-mobile-360.png) · [Impor 360 px](../shots/stage-07/16-impor-mobile-360.png) |

