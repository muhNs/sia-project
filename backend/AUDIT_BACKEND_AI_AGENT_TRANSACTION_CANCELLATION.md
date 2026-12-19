# Audit Backend AI Agent Tahap 08 · Pembatalan Transaksi

## Penyebab dan cakupan

Sebelumnya teks lanjutan dari composer selalu masuk sebagai `clarify`. Resolver dapat memilih satu transaksi, tetapi kontrak hanya menyediakan `cancel` untuk menutup seluruh thread. Saat pengguna memilih target untuk usulan yang belum terbentuk, jawaban pemilihan target dapat menggantikan instruksi yang sebelumnya belum diterapkan. Bentuk `jurnal pertama` dan `transaksi ke dua` juga belum tercakup oleh pencocok target.

Baseline sebelum perubahan mereproduksi masalah dengan batch sintetis. Sebanyak 32 tes API dan workflow existing lulus. Pemeriksaan Tahap 08 mencakup backend, kontrak REST, checkpoint, dan penyimpanan DRAFT di MySQL uji. Dependensi provider diganti dengan fixture untuk menguji hasil dan jumlah panggilan secara deterministik.

## Workflow dan kontrak

| Bagian | Sebelum | Setelah Tahap 08 |
|---|---|---|
| Awal graph | START masuk ke `parse_and_clarify`. | Jalur awal yang sama. Registrasi node dan edge dibandingkan dengan baseline. |
| Parsing dan review | Pilihan target tunggal. `cancel` berlaku pada thread. | Resolver pendukung mengenali aksi transaksi tunggal dan beberapa target. Instruksi yang menunggu target dipertahankan pada checkpoint. |
| Lookup dan perencanaan | Usulan dikelompokkan menurut kandidat CoA, referensi dan validasi jurnal. | Pembatalan langsung kembali ke review. Jalur lookup dan perencanaan existing memproses replanning bila revisi gabungan membutuhkannya. Batch sebelum perubahan tetap dapat dibaca selama proses. |
| Approval dan penyimpanan | Semua transaksi harus valid. | Hanya transaksi aktif yang berpartisipasi. Versi, scope, validasi ulang dan idempotensi diperiksa sebelum jurnal dibuat. |
| REST | `clarify`, `edit`, `approve`, `cancel`, dan retry. | Endpoint yang sama menerima `cancel_transaction` dan `restore_transaction`. Snapshot menambah `sequence`, `affected_transaction_ids` dan `transaction_summary`. |

Status `CANCELLED` pada usulan mempertahankan ID, urutan, fakta, proposal, dan status sebelum pembatalan di checkpoint. Pemulihan memeriksa ulang proposal terhadap CoA cabang. Jika seluruh transaksi dibatalkan, thread memakai keadaan review yang masih dapat ditindaklanjuti, dengan `transaction_summary.active=0` dan `can_approve=false`. `cancel` tetap merupakan aksi terminal untuk sesi.

Backend memvalidasi target dari thread yang dimiliki akuntan dan menolak versi usulan lama. Pembatalan dan pemulihan memakai lock thread MySQL yang sudah tersedia. Perubahan lifecycle dipublikasikan ke metadata MySQL setelah checkpoint yang diterima tersimpan. Jika publikasi metadata tertunda, pembacaan menunjukkan versi checkpoint yang sudah lengkap dan mutasi berikutnya menyinkronkan versi di bawah lock. Pada kegagalan provider saat aksi gabungan, checkpoint yang terlihat masih membawa transaksi yang sebelumnya diterima. Retry melanjutkan proses yang gagal.

Jumlah endpoint aplikasi tetap 55. OpenAPI diekspor langsung dari aplikasi. Lihat [kontrak REST API](docs/api/REST_API.md#tahap-04-dan-08--ai-agent) dan [snapshot OpenAPI](docs/api/openapi.json).

## Berkas perubahan

| Berkas | Perubahan |
|---|---|
| [schemas.py](app/services/ai_agent/schemas.py) | Aksi terstruktur, daftar ID unik, status transaksi, urutan dan ringkasan. |
| [revision.py](app/services/ai_agent/graph/revision.py) dan [review_actions.py](app/services/ai_agent/graph/review_actions.py) | Variasi target, instruksi menunggu target, resolusi tindakan gabungan dan konflik. |
| [state.py](app/services/ai_agent/graph/state.py), [nodes.py](app/services/ai_agent/graph/nodes.py) dan [workflow.py](app/services/ai_agent/graph/workflow.py) | Lifecycle usulan, working copy untuk perubahan gabungan, approval transaksi aktif dan persistensi checkpoint. |
| [service.py](app/services/ai_agent/service.py) | Validasi keanggotaan target, ringkasan snapshot, pemulihan versi metadata. |
| [Tes workflow](tests/test_ai_agent_transaction_cancellation.py), [tes API](tests/test_ai_agent_api.py) dan [tes MySQL](tests/test_ai_agent_service_database.py) | Regresi, pembatalan massal, pemulihan, scope, versi, restart, konkurensi, nilai DRAFT dan rekonsiliasi. |

## Hasil penerimaan

| ID | Hasil | Bukti |
|---|---|---|
| A01 | PASS | Transaksi valid, perlu klarifikasi, atau perlu koreksi dapat dikeluarkan sehingga statusnya tidak menahan approval transaksi aktif. |
| A02 | PASS | Beberapa target yang sah diproses bersama. Target asing, daftar ID berulang, dan konflik antara UI serta teks ditolak atau diklarifikasi tanpa mutasi. |
| A03 | PASS | Pembatalan berulang mempertahankan versi. ID, urutan, fakta, dan usulan lain tetap sama. |
| A04 | PASS | Batch dengan semua usulan dibatalkan menolak approval dan masih dapat dipulihkan atau ditutup lewat pembatalan sesi. |
| A05 | PASS | Akun yang dinonaktifkan mengubah hasil pemulihan menjadi perlu koreksi. |
| A06 | PASS | Pembatalan terstruktur dan pembatalan teks yang jelas menghasilkan nol panggilan provider. Keduanya kembali ke review tanpa lookup atau retrieval tambahan. |
| A07 | PASS | Bentuk jurnal/transaksi, ordinal, `ke dua`, beberapa target, dan rujukan kepada item yang dibatalkan diuji. |
| A08 | PASS | `tidak perlu` yang ambigu meminta penjelasan tanpa mengubah usulan. |
| A09 | PASS | Pemilihan target melanjutkan instruksi pinjaman bank Rp50 juta yang disimpan sebelumnya. |
| A10 | PASS | `abaikan transaksi pertama dan lanjutkan kedua` menyisakan transaksi kedua pada batch dua transaksi. |
| A11 | PASS | Pembatalan dan revisi nominal berhasil bersama. Konflik atau kegagalan planner mempertahankan batch lama. Setelah retry berhasil, kedua perubahan muncul pada versi baru. |
| A12 | PASS | Approval menyimpan tepat proposal aktif dan valid. Versi lama, belum valid dan batch kosong ditolak. |
| A13 | PASS | Pengujian MySQL merebut lock thread antara cancel dan approve. Hanya satu aksi terhadap versi lama yang bisa diterapkan. Replay approval mengembalikan jurnal yang sama. |
| A14 | PASS | Cakupan pengguna/cabang pada tes API existing dan penolakan target antar-thread pada aksi pembatalan diuji. |
| A15 | PASS | Aksi yang mengubah sesi terminal ditolak. Replay approval dengan versi yang sudah tersimpan tetap idempoten. |
| A16 | PASS | Instruksi bertahan saat ganti model, checkpoint yang dibuka ulang dan snapshot lama tanpa urutan eksplisit. Uji MySQL juga memutus sinkronisasi metadata sesaat setelah checkpoint tersimpan, lalu melanjutkan dengan versi terbaru. |
| A17 | PASS | Pembatalan tidak menciptakan jurnal. Uji posting manual dan rekonsiliasi memakai aplikasi akuntansi yang sama pada MySQL terisolasi. |
| A18 | PASS | Regresi penuh selesai dengan 162 lulus, 0 gagal, dan 4 dilewati pada run utama. |

Regresi penuh memakai MySQL 8.0.36 terisolasi dengan test suite yang mengaktifkan varian MySQL. Dua pengujian provider live dilewati. Kasus lock Referensi Jurnal yang dilewati pada SQLite lulus pada varian MySQL. Kasus snapshot Dashboard yang dilewati pada SQLite juga lulus saat delapan tes Dashboard diulang pada MySQL. Tes reset password yang awalnya gagal memakai fixture 9 karakter di bawah asumsi lama. Isinya disesuaikan menjadi di bawah batas aktual 8 karakter dan tes lulus pada run akhir. Aturan autentikasi yang berlaku tetap digunakan.

### Rekonsiliasi

Fixture MySQL terdiri dari usulan pinjaman bank Rp50.000.000 dengan pertanyaan terbuka, pembelian bahan baku tunai Rp5.000.000, dan beban listrik tunai Rp750.000. Pembatalan pinjaman menghasilkan dua transaksi aktif, nol panggilan provider, dan total debit dan kredit masing-masing Rp5.750.000. Approval menyimpan dua DRAFT. Laba rugi periode itu masih nol sebelum posting. Setelah posting manual, beban Rp750.000 tercatat pada laba rugi dan mutasi kredit kas Rp5.750.000 tampil pada ledger.

### Batas verifikasi

Pengujian memakai data sintetis dan provider tiruan. MySQL pengujian memakai instance tersendiri. Tahap 08 tidak menambah migrasi. Adapter frontend yang ada sudah mengirim teks lanjutan sebagai `clarify`. Status transaksi `CANCELLED`, tombol pembatalan atau pemulihan per item, dan ringkasan transaksi aktif masih perlu dipetakan di frontend pada pekerjaan berikutnya. Saat ini adapter bisa menampilkan item yang dibatalkan sebagai perlu koreksi atau sebagai tersimpan setelah approval batch. Acuan tampilan yang benar adalah status tiap transaksi, `transaction_summary`, dan `saved_journals`.
