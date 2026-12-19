# PRD Frontend Tahap 08 · Pembatalan Transaksi AI Agent

- **Status** · Siap untuk implementasi frontend
- **Halaman** · AI Agent, `/ai-agent`
- **Prasyarat** · Backend Tahap 08 dan frontend Tahap 07

## 1. Tujuan dan cakupan

Pengguna ACCOUNTANT perlu dapat membatalkan satu atau beberapa usulan transaksi tanpa kehilangan transaksi lain dalam thread yang sama. Selama thread masih aktif, usulan yang dibatalkan dapat dipulihkan. Pengguna tetap dapat memakai chat untuk membatalkan, memulihkan, atau merevisi usulan.

Tahap ini mencakup adapter API, state thread, composer, kartu usulan, pemilihan transaksi, konfirmasi aksi, ringkasan batch, dan tampilan hasil persetujuan di halaman AI Agent. Backend Tahap 08 menyediakan seluruh operasi melalui API yang sudah ada. Perubahan jurnal DRAFT yang sudah tersimpan, posting, CoA, laporan, hak akses backend, dan migrasi database berada di luar cakupan.

### Kondisi frontend saat ini

Composer sudah mengirim `clarify` ke thread aktif. Aksi **Batalkan sesi** sudah mengirim `cancel` untuk menutup seluruh thread. Adapter belum memetakan status transaksi `CANCELLED`. Pada halaman review, status tersebut jatuh ke **Perlu koreksi**. Setelah approval batch, adapter saat ini dapat memberi label **Draf tersimpan** pada seluruh transaksi. Badge, kartu, dan ringkasan perlu memakai status per item dan hasil aktual dari server.

## 2. Pengalaman pengguna

### Membatalkan usulan

1. Pada transaksi aktif, tampilkan aksi **Batalkan transaksi** selama sesi bisa menerima aksi. Bila ada lebih dari satu transaksi, pengguna juga dapat memilih beberapa transaksi aktif dan memakai **Batalkan yang dipilih**.
2. Dialog menampilkan nomor urut dan deskripsi transaksi yang dipilih. Sediakan **Kembali** dan **Batalkan transaksi**. Jelaskan bahwa usulan akan dikeluarkan dari batch aktif dan masih dapat dipulihkan sebelum sesi selesai.
3. Kirim satu request terstruktur dengan semua ID yang dikonfirmasi. Pantau hasil server sebelum mengubah kartu atau jumlah aktif.
4. Setelah sukses, tampilkan badge **Dibatalkan** dan konfirmasi singkat yang menyebut nomor terdampak. Pertahankan posisi, nomor, dan histori setiap transaksi. Sembunyikan aksi edit dan pilihan target klarifikasi aktif pada kartu yang dibatalkan.

### Memulihkan usulan

1. Pada kartu **Dibatalkan**, sediakan **Pulihkan transaksi**. Bila beberapa kartu dibatalkan, sediakan pemilihan beberapa item dan **Pulihkan yang dipilih**. Kelompok pembatalan dan pemulihan selalu terpisah.
2. Setelah server mengembalikan snapshot, gunakan status yang diterima. Pemulihan dapat menghasilkan **Siap ditinjau**, **Perlu klarifikasi**, atau **Perlu koreksi**. Tampilkan pertanyaan atau isu terkini jika transaksi memerlukan tindak lanjut.
3. Jika transaksi belum memenuhi syarat, pertahankan tindakan review yang relevan. Persetujuan mengikuti `can_approve` dari server.

### Melanjutkan lewat chat

- Kirim teks, seperti **“Batalkan transaksi pertama”** atau **“Batalkan transaksi pertama dan ubah nominal transaksi kedua menjadi 5 juta”**, sebagai `clarify` pada thread aktif. Tampilkan balasan backend dan terapkan perubahan kartu dari snapshot yang sama.
- Jika server meminta target, pertahankan percakapan dan kirim balasan seperti **“jurnal kedua”** ke thread yang sama. Frontend tidak perlu menafsirkan ordinal atau menyusun ulang pesan awal karena instruksi tersimpan di checkpoint backend.
- Pemilih target revisi tetap menyediakan **Tentukan dalam pesan**. Pengguna dapat mengosongkan target dropdown untuk instruksi yang menyebut beberapa target. Jika dropdown dan teks bertentangan, tampilkan klarifikasi dari server tanpa mengganti pilihan secara otomatis.
- Pisahkan **Batalkan sesi** dari **Batalkan transaksi** secara visual dan pada dialog. Konfirmasi pembatalan sesi menyebut bahwa semua usulan pada thread akan ditutup. Composer dan aksi per item menjadi baca saja pada thread terminal.

### Ringkasan, semua dibatalkan, dan hasil simpan

| Keadaan | Tampilan dan aksi |
|---|---|
| Ada transaksi aktif | Tampilkan jumlah aktif dan dibatalkan. Gunakan total debit/kredit aktif dari server. Tampilkan jumlah perlu klarifikasi atau koreksi bila relevan. |
| Semua transaksi dibatalkan | Tampilkan **Semua transaksi dibatalkan** beserta tindakan pemulihan. Kartu historis tetap tersedia. Tombol **Setujui dan simpan draf** nonaktif. Thread masih bisa menerima pemulihan atau pembatalan sesi. |
| Request sedang berjalan | Tunjukkan aksi yang sedang diproses. Tutup peluang mutasi paralel pada thread yang sama, termasuk edit, approval, dan pembatalan sesi. Pertahankan snapshot terakhir sampai respons valid diterima. |
| Menunggu retry | Tampilkan tombol retry existing saat `can_retry=true`. Setelah hasil diterima, gunakan snapshot terbaru untuk semua kartu dan ringkasan. |
| Thread `DRAFT_SAVED` | Tampilkan jurnal tersimpan per transaksi yang memiliki pasangan `saved_journals`. Kartu `CANCELLED` tetap berlabel **Dibatalkan** dan tidak mempunyai tautan jurnal. Seluruh kartu baca saja. |
| Thread `CANCELLED` | Tampilkan sesi dibatalkan dan pertahankan riwayat. Aksi per item, persetujuan, dan composer ditutup. |

## 3. Kontrak integrasi

Gunakan request client, autentikasi cookie, header mutasi dan penanganan sesi yang sudah dipakai frontend. Aksi hanya tersedia pada thread milik pengguna aktif. Backend menentukan cabang dari sesi. Panggilan daftar thread tetap memakai `page` dan `page_size`.

| Operasi | Endpoint | Penggunaan frontend |
|---|---|---|
| Baca snapshot | `GET /api/v1/ai-agent/threads/{thread_id}` | Membuka ulang, menyegarkan request yang hasilnya belum diketahui, dan memulihkan konflik versi. |
| Ubah usulan | `POST /api/v1/ai-agent/threads/{thread_id}/actions` | Kirim `cancel_transaction`, `restore_transaction`, atau aksi existing `clarify`, `edit`, `approve`, `cancel`. |
| Ulangi langkah gagal | `POST /api/v1/ai-agent/threads/{thread_id}/actions?retry=true` | Request tanpa body jika snapshot memperbolehkan retry. |

### Payload

Ambil `proposal_version` dari snapshot yang sedang ditinjau. Kirim 1–100 ID unik dalam `transaction_ids` untuk pembatalan atau pemulihan terstruktur. Jangan memakai nomor urut, indeks array, atau ID jurnal sebagai ID transaksi. Contoh berikut merupakan dua request terpisah dengan data sintetis.

```json
{"action":"cancel_transaction","proposal_version":3,"transaction_ids":["txn_001","txn_003"]}
```

```json
{"action":"restore_transaction","proposal_version":4,"transaction_ids":["txn_001"]}
```

Untuk chat, gunakan `answer` dan `transaction_id` opsional bila pengguna memilih satu target dari dropdown.

```json
{"action":"clarify","proposal_version":4,"answer":"Kembalikan jurnal pertama"}
```

### Sumber data UI

| Field snapshot | Aturan pemetaan |
|---|---|
| `transactions[].transaction_id`, `sequence`, `status` | Gunakan ID sebagai key dan target aksi. Gunakan `sequence` untuk nomor tampilan. Pertahankan nomor walaupun usulan lain dibatalkan. Status transaksi `CANCELLED` dipetakan secara eksplisit sebelum memeriksa apakah thread sudah menyimpan DRAFT. |
| `transaction_summary.total`, `active`, `cancelled`, `valid`, `needs_clarification`, `needs_correction` | Gunakan angka dari backend untuk ringkasan. Kuantitas transaksi aktif berasal dari `active`, bukan panjang `transactions` karena kartu histori tetap dikirim. |
| `transaction_summary.total_debit`, `total_credit`, `ready` | Format string desimal sebagai Rupiah dengan formatter uang existing. `ready` mencerminkan kesiapan batch pada snapshot. |
| `can_approve`, `can_retry`, `status`, `waiting_for` | Gunakan guard UI dan lifecycle thread dari server. Operasi hanya tersedia saat thread aktif sedang menunggu aksi dan tidak berkonflik dengan request berjalan. |
| `affected_transaction_ids` | Setelah aksi, gunakan sebagai petunjuk untuk menyorot perubahan pada respons saat ini. Jangan mengulang notifikasi ketika snapshot yang sama dibuka dari histori. Daftar kosong berarti tidak ada perubahan yang ditandai. |
| `saved_journals[]` | Cocokkan berdasarkan `transaction_id`. Tautan jurnal dan nomor transaksi tersimpan hanya muncul untuk pasangan yang benar-benar ada. |
| `messages`, `questions`, `issues`, `edit_issues` | Tampilkan pesan hasil aksi dan pertanyaan yang dikirim server. Kartu dibatalkan boleh menyimpan detail historis tanpa menampilkan pertanyaan historis sebagai pekerjaan aktif. |

Backend menaikkan versi saat perubahan material diterapkan. Pembatalan atau pemulihan ulang pada kondisi yang sama dapat berstatus `200` dengan versi yang sama. Respons `200` dari chat dapat berisi pertanyaan klarifikasi tanpa perubahan transaksi. Gunakan status dan ringkasan respons untuk membedakan kedua keadaan, lalu bersihkan pemilihan yang sudah tidak berlaku.

### Konflik dan kegagalan

| Hasil | Penanganan frontend |
|---|---|
| `401` | Ikuti mekanisme pemulihan sesi existing. Jika sesi berakhir, ikuti alur login dan jangan terus mengirim mutasi. |
| `403` atau `404 thread_not_found` | Nonaktifkan tindakan pada thread tersebut. Gunakan penanganan akses atau histori existing dan hilangkan pilihan target yang sudah tidak dapat digunakan. |
| `404 transaction_not_found` | Segarkan snapshot thread dan minta pengguna memilih ulang. |
| `409 stale_version` atau `session_conflict` | Ambil snapshot terbaru. Tampilkan bahwa batch sudah berubah. Aksi yang tertunda perlu ditinjau dan dikonfirmasi ulang atas versi terbaru. |
| `409 session_finished` atau `batch_not_ready` | Terapkan snapshot terbaru, tampilkan status terminal atau kondisi review, dan sesuaikan tombol approval. |
| `409 transaction_cancelled` | Segarkan item dan arahkan ke pemulihan jika sesi masih aktif. |
| `422` | Tampilkan error field atau isu yang relevan. Pertahankan tampilan snapshot yang masih berlaku. |
| `503`, `504`, atau koneksi terputus | Jika hasil request belum diketahui, muat snapshot thread terlebih dahulu. Retry langkah terakhir hanya ketika `can_retry=true`. Untuk aksi yang belum terjadi, minta konfirmasi baru setelah membaca versi terkini. |

## 4. Penempatan perubahan frontend

| Bagian | Pekerjaan |
|---|---|
| `features/ai-agent/api/aiAssistant.contract.ts` | Tambahkan field wire Tahap 08 dan tipe aksi. Pertahankan `snake_case` untuk data API. |
| `features/ai-agent/types/aiAssistant.types.ts` | Tambahkan status per transaksi `CANCELLED`, ringkasan batch, ID terdampak, dan union aksi cancel/restore transaksi. |
| `features/ai-agent/api/aiAssistant.api.ts` | Petakan snapshot dan serialisasi `transaction_ids`. Cocokkan hasil simpan dari `saved_journals` berdasarkan ID, tanpa mengandalkan urutan respons. |
| `features/ai-agent/hooks/useAgentThread.ts` | Gunakan jalur action existing untuk pembatalan dan pemulihan. Ikat respons dan pilihan ke thread yang sama. Gunakan mekanisme existing untuk membatalkan request lama saat berpindah thread dan menerima snapshot terbaru setelah konflik. |
| `features/ai-agent/pages/AgentPage.tsx` dan komponen usulan | Tambahkan aksi per item, pemilihan beberapa item, dialog, badge, ringkasan aktif, dan keadaan kosong. Pertahankan jalur composer, model, dan retry. |

Gunakan komponen dialog dan badge existing. Pastikan fokus berpindah ke dialog ketika terbuka, kembali ke pemicu setelah ditutup, dan pesan keberhasilan serta kegagalan dapat dibaca pembaca layar. Gunakan label status yang terbaca tanpa mengandalkan warna. Pada layar sempit, jaga tombol dan ringkasan tetap dapat diakses tanpa scroll horizontal.

## 5. Kriteria penerimaan

| ID | Skenario | Hasil yang diharapkan |
|---|---|---|
| FE08-01 | Batalkan satu usulan yang belum lengkap atau sudah valid | Kartu berlabel **Dibatalkan**. Nomor, status, dan detail kartu lain tetap sesuai respons. Tidak ada jurnal yang dibuat. |
| FE08-02 | Pilih beberapa usulan lalu batalkan | Dialog menampilkan semua target. Satu request berisi ID unik. Badge dan ringkasan diperbarui setelah respons. |
| FE08-03 | Pulihkan satu atau beberapa usulan | Gunakan status hasil validasi dari backend. Jika CoA berubah, tampilkan isu koreksi. |
| FE08-04 | Semua transaksi dibatalkan | Pemulihan masih tersedia. Approval nonaktif. Sesi masih dapat ditutup melalui **Batalkan sesi**. |
| FE08-05 | Kirim “batalkan transaksi pertama dan lanjutkan kedua” | Aksi diproses pada thread yang sama. Transaksi kedua tetap aktif dan dapat diklarifikasi atau disetujui sesuai respons. |
| FE08-06 | Target chat ambigu atau informasi target bertentangan | Tampilkan pertanyaan server. Balasan pemilihan target melanjutkan instruksi sebelumnya pada thread yang sama. Kartu berubah hanya jika snapshot mengonfirmasinya. |
| FE08-07 | Versi telah berubah saat dialog terbuka | UI mengambil snapshot terbaru dan meminta konfirmasi ulang. Aksi lama tidak dikirim otomatis dengan versi baru. |
| FE08-08 | Pengguna menyetujui batch yang punya item dibatalkan | Kartu dibatalkan tetap berlabel **Dibatalkan**. Tautan jurnal muncul hanya untuk hasil `saved_journals`, dengan status **Draf tersimpan**. |
| FE08-09 | Batalkan seluruh sesi | Dialog menjelaskan cakupan sesi. Konfirmasi membuat thread terminal dan menutup aksi per item. |
| FE08-10 | Reload halaman, pindah thread saat request berjalan, atau retry setelah timeout | Snapshot terbaru sesuai thread yang dilihat. Tidak ada notifikasi pembatalan ulang dari histori atau mutasi otomatis setelah hasil belum diketahui. |
| FE08-11 | Akun atau sesi tanpa akses mencoba membuka thread | UI menangani respons akses existing dan tidak menampilkan operasi untuk thread tersebut. |
| FE08-12 | Navbar, model, revisi, retry, dan editor jurnal dipakai setelah perubahan | Alur Tahap 07 tetap berjalan. Kontrol pembatalan dan pemulihan dapat digunakan dengan keyboard serta pada layar mobile. |

## 6. Rencana verifikasi frontend

- Tes adapter mencakup serialisasi kedua aksi, pemetaan `CANCELLED`, urutan yang stabil, summary, dan pencocokan `saved_journals` berdasarkan ID.
- Tes hook atau komponen mencakup konfirmasi bulk, versi stale, respons `200` tanpa perubahan, pemulihan dengan isu, semua dibatalkan, dan respons yang terlambat dari thread lain.
- Uji integrasi browser dilakukan terhadap backend test Tahap 08, memakai akun dan data sintetis. Fixture utama memuat usulan pinjaman Rp50 juta, pembelian bahan baku Rp5 juta, dan beban listrik Rp750 ribu. Batalkan pinjaman, pastikan total aktif Rp5.750.000, kemudian setujui dan periksa hanya dua tautan DRAFT yang tampil.
- Jalankan build, lint, dan suite frontend existing. Catat hasil implementasi aktual sebelum menandai pekerjaan selesai.

Acuan kontrak dan hasil pengujian backend tersedia di [REST API](api/REST_API.md), [OpenAPI](api/openapi.json), dan [audit backend Tahap 08](../AUDIT_BACKEND_AI_AGENT_TRANSACTION_CANCELLATION.md).
