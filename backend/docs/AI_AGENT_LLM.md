# AI Agent tahap 2 dan 3

Integrasi LLM sinkron untuk workflow enam node. Konfigurasi memakai loader backend
[Settings](../app/core/config.py), bukan pembacaan environment terpisah di adaptor.
Endpoint HTTP dan pilihan model per sesi tersedia melalui service tahap 3.
Lihat [kontrak API v1](#api-service-tahap-3-kontrak-v1) untuk integrasi frontend.

## Titik integrasi aktual

| Node | Pemanggilan dan kontrak |
| --- | --- |
| `input_domain_guard` | `classify_domain(text)` menghasilkan `DomainDecision`. |
| `parse_and_clarify` | `parse_transactions(text)` menghasilkan `list[ParsedTransaction]` melalui `ParsedBatch`; `clarify(facts, answer)` menghasilkan `TransactionFacts`. |
| `lookup_and_classify_accounts` | Model memanggil tool `search_active_accounts`, membaca hasilnya, lalu menghasilkan `AccountChoices`. Adaptor memvalidasi kode terhadap hasil tool transaksi dan role tersebut. |
| `form_and_validate_journals` | Pembentukan awal jurnal tetap deterministik. Jika validator backend menolak kandidat, satu revisi LLM melalui `revise_proposal` menghasilkan `JournalDraftPayload`, lalu divalidasi backend lagi. |
| `human_review` | Interrupt dan persetujuan pengguna; tidak memanggil LLM. Klarifikasi tetap mengikuti jalur node 5 ke node 2. |
| `save_drafts_and_confirm` | Menyimpan batch `DRAFT` melalui service Jurnal dan mekanisme idempotensi tahap 1; tidak memanggil LLM. |

Implementasi berada di [llm.py](../app/services/ai_agent/llm.py),
[tools.py](../app/services/ai_agent/tools.py),
[nodes.py](../app/services/ai_agent/graph/nodes.py), dan
[workflow.py](../app/services/ai_agent/graph/workflow.py).
Pemilihan akun yang sebelumnya deterministik sekarang melewati model dan tool CoA.
Class `FakeLLM`, fallback default, impor, dan subclass pengujian lamanya sudah dihapus.
Titik masuk graph adalah `WorkflowSession`. API tahap 3 menggunakan
`AIAgentService` dan router `/api/v1/ai-agent`.

## Environment dan katalog

Tambahkan bagian AI dari [.env.example](../.env.example) ke [.env](../.env)
backend yang sudah ada, isi kredensial provider yang akan dipakai, lalu restart backend.
Jangan menimpa konfigurasi database atau autentikasi yang sudah digunakan.

| Kunci | Provider | ID template |
| --- | --- | --- |
| `gemini` | `google_genai` / `ChatGoogleGenerativeAI` | `gemini-3.1-flash-lite` |
| `gpt` | `openai` / `ChatOpenAI` | `gpt-4.1-mini` |
| `grok` | `xai` / `ChatXAI` | `grok-3-mini` |
| `gabungan` | Gemini secara default, GPT pada `lookup_and_classify_accounts` | Mengikuti ID entri tunggal di konfigurasi. |

ID di atas adalah nilai awal yang dapat diganti lewat `AI_*_MODEL_ID` sesuai akses
akun provider. Ketersediaan opsi berdasarkan kredensial terisi; autentikasi dan akses
varian diperiksa provider saat panggilan nyata dilakukan.

`AI_DEFAULT_MODEL_KEY` digunakan saat argumen pilihan kosong. `AI_EXTRA_MODELS`
menambah varian dari provider yang didukung tanpa mengubah kode. Contoh:

```dotenv
AI_EXTRA_MODELS=[{"model_key":"gpt_lain","provider":"openai","model_id":"gpt-4.1","label":"GPT varian lain"}]
AI_MODEL_COMBINATIONS=[{"model_key":"gabungan","label":"Gemini + GPT","default_model_key":"gemini","models_by_node":{"lookup_and_classify_accounts":"gpt"}}]
AI_LLM_TIMEOUT_SECONDS=60
AI_LLM_MAX_RETRIES=1
```

JSON, kunci duplikat, provider, referensi profil, dan nama node divalidasi saat
konfigurasi dimuat. Profil hanya boleh menunjuk model tunggal dan node LLM pada
tabel integrasi. Aplikasi dapat dimuat dengan kredensial LLM kosong; klien dibuat
saat panggilan pertama. Opsi dengan provider kosong, termasuk profil yang
bergantung padanya, disaring oleh katalog:

```python
from app.core.config import get_settings
from app.services.ai_agent.llm import ModelCatalog

catalog = ModelCatalog(get_settings())
options = catalog.list_options()  # Identitas publik, tanpa API key.
resolved = catalog.resolve("gabungan")  # Pesan jelas jika tidak tersedia.
```

## Menjalankan dan melanjutkan graph

```python
from uuid import uuid4
from sqlalchemy.orm import Session
from app.database.session import get_engine
from app.services.ai_agent.graph.checkpointer import open_sqlite_checkpointer
from app.services.ai_agent.graph.workflow import (
    WorkflowSession, build_workflow, database_dependencies,
)

dependencies = database_dependencies(lambda: Session(get_engine()), user_id=trusted_user_id)
with open_sqlite_checkpointer("checkpoints.sqlite") as saver:
    session = WorkflowSession(build_workflow(dependencies, saver), dependencies.store)
    thread_id = str(uuid4())
    result = session.start({
        "thread_id": thread_id,
        "text": "Tagihan listrik Rp350.000 tanggal 2026-11-29",
    }, model_key="gabungan")
    current = session.state(thread_id)
    result = session.resume(thread_id, {
        "action": "clarify",
        "proposal_version": current["proposal_version"],
        "transaction_id": current["transactions"][0]["transaction_id"],
        "answer": "transfer dari Bank BCA",
    }, model_key="grok")
```

`trusted_user_id` berasal dari autentikasi backend. Gunakan `thread_id` yang sama
dan checkpointer persisten untuk membuka sesi lama. Pemilihan adalah argumen
runtime `model_key`; kontrak payload tahap 1 tidak berubah. Ketika menyuntikkan
`LLMAdapter(settings)` untuk konfigurasi khusus, berikan
`ModelCatalog(settings)` sebagai argumen ketiga `WorkflowSession`.

Setiap start, resume, atau retry membekukan pemetaan model/provider/ID sebelum
graph berjalan. Muat ulang konfigurasi untuk run berikutnya dengan restart backend
atau `get_settings.cache_clear()`; bangun ulang katalog/adaptor jika memakai
konfigurasi yang disuntikkan. Pergantian pilihan saja tidak menaikkan versi usulan.
Transaksi yang tidak menjadi sasaran klarifikasi tetap dipertahankan.

State menyimpan `model_selection`, `model_usage`, serta `llm_origins` pada setiap
transaksi untuk penelusuran asal ekstraksi, klasifikasi, dan revisi. Semua berupa
data JSON. Klien dan pesan SDK tidak dimasukkan ke checkpoint. Pasangan permintaan
dan hasil tool dipertahankan dalam percakapan provider selama satu putaran node.

## Kegagalan dan validasi

Timeout berlaku per panggilan. Retry transport hanya di adaptor; retry SDK
dinonaktifkan. `AI_LLM_MAX_RETRIES` adalah retry tambahan, sehingga nilai `1`
mengizinkan paling banyak dua percobaan. Timeout, koneksi, dan status sementara
dapat dicoba ulang. Kredensial ditolak, keluaran Pydantic tidak valid, dan akun
di luar hasil tool menghasilkan error yang aman tanpa pergantian model otomatis.
Putaran tool juga dibatasi.

Retry memakai jeda eksponensial 1, 2, 4, lalu maksimal 8 detik, ditambah jitter
acak 0 sampai 0,5 detik. Jeda hanya dilakukan jika masih ada anggaran retry.
Error autentikasi, model tidak tersedia, serta kode kredit/kuota habis yang dikenali
tidak diulang. SDK tetap tidak mengambil retry tambahan di luar adaptor.

Error mempunyai atribut aman `code` dan `http_status`; service meneruskannya tanpa
mendeteksi kategori error dari teks pesan:

| `code` | HTTP API backend | Arti |
| --- | --- | --- |
| `provider_busy` | 503 | Provider mengembalikan 503, layanan sibuk/tidak tersedia. |
| `provider_timeout` | 504 | Timeout atau deadline terlampaui. |
| `provider_rate_limited` | 503 | Provider membatasi laju permintaan (429). |
| `provider_quota_exhausted` | 503 | Kredit/kuota habis yang teridentifikasi dari kode provider atau HTTP 402. |
| `provider_auth_error` | 503 | Kredensial/akses provider ditolak (401/403). |
| `provider_model_not_found` | 503 | Model provider tidak ditemukan/tidak tersedia (404). |
| `provider_unavailable` | 503 | Gangguan provider lain atau respons tidak sesuai kontrak. |

HTTP tersebut adalah status API aplikasi, bukan salinan semua status provider.
Error 401/403 provider tidak menandakan cookie login pengguna aplikasi kedaluwarsa.

`AgentLLMError` menyertakan node/provider/ID tanpa respons SDK atau API key.
Snapshot checkpoint terakhir tetap dapat dibuka. Transaksi menyimpan
`last_valid_proposal` ketika fakta atau klasifikasi sedang direvisi. Usulan lama
tersebut hanya untuk peninjauan; persetujuan diblokir sampai revisi lolos validator.
Setelah memperbaiki penyebab error, panggil `session.retry(thread_id, model_key=...)`.
Retry memakai checkpoint dan aksi yang telah diterima, tanpa mengirim aksi pengguna
baru. `resume` digunakan untuk sesi yang sedang berhenti di interrupt.

Koreksi manual selalu memakai validator Jurnal backend. LLM hanya mempunyai tool
baca CoA; persetujuan dan penyimpanan tetap melalui node backend tahap 1.

Pemisahan tool dan keluaran terstruktur mengikuti dokumentasi resmi OpenAI tentang
[function calling](https://developers.openai.com/api/docs/guides/function-calling)
dan [structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs).
Ketiga adaptor memakai `with_structured_output(..., method="function_calling")`
dan validasi Pydantic pada batas adaptor. SDK Gemini mengabaikan sebagian kata
kunci JSON Schema seperti `additionalProperties`; validasi lokal tetap menolak
field tambahan dan respons tidak sesuai skema.

## Verifikasi 29 November 2026

Python 3.11.5, LangGraph 1.2.24, langchain-core 1.8.5,
langchain-google-genai 4.5.3, langchain-openai 1.8.5, dan langchain-xai 1.4.1.
Dependensi provider ditambahkan ke [requirements.txt](../requirements.txt).

| Pemeriksaan | Hasil |
| --- | --- |
| Suite AI offline | 22 pengujian lulus: 13 pengujian adaptor/katalog dan 9 pengujian workflow. Uji API nyata dan MySQL bersifat opt-in. |
| Suite backend lengkap dengan origin pengujian | 40 pengujian: 37 lulus, 2 dilewati (MySQL/API nyata opt-in), 1 gagal pada validasi password pengguna yang tidak terkait integrasi AI. Uji MySQL dijalankan terpisah dan lulus. |
| Model tunggal dan profil gabungan | Semua lulus dengan mock respons SDK: tool CoA, pembacaan hasil tool, keluaran Pydantic, batch tiga transaksi, klarifikasi, edit manual, persetujuan dan penyimpanan. |
| Varian teruji offline | `gemini-2.5-flash`, `gpt-4.1-mini`, `grok-3-mini`; varian tambahan juga diuji dengan ID konfigurasi khusus. Ini bukan sertifikasi akses API nyata. |
| Konfigurasi | Template dibaca loader backend; JSON, opsi tak tersedia, ID/default baru, dan override profil diuji. |
| Checkpoint | Buka ulang SQLite, ganti model pada klarifikasi, pertahankan ID/histori/transaksi lain, asal revisi, versi yang tidak berubah pada jawaban sama, dan retry setelah timeout lulus. |
| Error | Respons salah, akun asing, autentikasi, rate limit Google, timeout, batas retry, dan usulan valid terakhir diuji. |
| MySQL nyata dengan respons LLM dimock | Lulus pada database sementara: migrasi, batch `DRAFT`, pemeriksaan pemilik, idempotensi/replay, validasi akun saat simpan, dan rollback atomik. Database uji dihapus setelah selesai. |
| API OpenAI nyata, `gpt-4.1-mini` | Dicoba; ditolak dengan `OpenAIAuthenticationError` pada domain guard. Belum ada keberhasilan tool/Pydantic pada API nyata. Perbaiki kredensial atau akses model lalu ulangi. |
| API Gemini dan xAI nyata | Tidak dijalankan karena kredensial kosong. |
| Pencarian implementasi lama | Tidak ada definisi atau referensi `FakeLLM` pada kode aplikasi dan pengujian Python. |

Pengujian offline memock `google.genai.models.Models.generate_content` dan
`openai.resources.chat.completions.Completions.create` (juga digunakan xAI).
Klien LangChain, serialisasi request, tool backend, dan parser Pydantic tetap asli.
Fixture berada di [ai_provider_responses.py](../tests/ai_provider_responses.py),
dengan skenario baru di [test_ai_agent_llm.py](../tests/test_ai_agent_llm.py).
[Pengujian workflow](../tests/test_ai_agent_workflow.py) dan
[pengujian database](../tests/test_ai_agent_database.py) juga sudah memakai adaptor baru.

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_ai_agent_llm tests.test_ai_agent_workflow -v
# MySQL: membuat database sementara, lalu menghapusnya setelah uji.
$env:RUN_AI_AGENT_DB_TEST = "1"
.\.venv\Scripts\python.exe -m unittest tests.test_ai_agent_database -v
Remove-Item Env:\RUN_AI_AGENT_DB_TEST
# Uji provider memakai API key lokal dan dapat memakai kuota akun uji.
$env:RUN_AI_AGENT_LIVE_TEST = "1"
.\.venv\Scripts\python.exe -m unittest tests.test_ai_agent_llm.LiveProviderTests -v
Remove-Item Env:\RUN_AI_AGENT_LIVE_TEST
```

Suite auth/user memakai origin `http://127.0.0.1:5173`. Konfigurasi lokal saat
pengerjaan hanya mengizinkan hostname `localhost`, sehingga suite awal menghasilkan
enam penolakan CSRF/CORS. Untuk menguji seluruh backend, izinkan origin pengujian
hanya pada proses tes; konfigurasi lokal tidak perlu diubah:

```powershell
.\.venv\Scripts\python.exe -c "import os,json,unittest; os.environ['CORS_ORIGINS']=json.dumps(['http://127.0.0.1:5173','http://localhost:5173']); result=unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.discover('tests')); raise SystemExit(not result.wasSuccessful())"
```

Satu kegagalan tersisa berada pada
[`test_create_detail_validation_and_duplicate_email`](../tests/test_users.py):
fixture password `short-secret` berjumlah 12 karakter diharapkan menghasilkan 422,
sedangkan [skema pengguna](../app/services/users/schemas.py) mengizinkan panjang
8–256 karakter sehingga request menghasilkan 201. Skema dan pengujian pengguna
tersebut tidak diubah pada tahap 2. Pemeriksaan dependensi `pip check`, kompilasi
Python, dan diagnostik editor pada berkas integrasi tidak menemukan masalah.

## API service tahap 3 (kontrak v1)

### Dasar audit dan penyimpanan

Audit 30 November 2026 menemukan `WorkflowSession.start`, `state`, `resume`, dan
`retry` sudah tersedia, sedangkan service/controller/router AI Agent masih berupa
placeholder. Autentikasi menggunakan cookie JWT HttpOnly melalui `authenticate`;
request mutasi memakai pemeriksaan origin dan `X-Requested-With` yang sama dengan
modul lain. Folder kerja tidak memiliki metadata Git.

MySQL development saat audit berada di revisi `e6a4c2f90b13`. Tabel
`ai_agent_threads` memiliki pemilik, judul, status, versi, hasil simpan, timestamp,
dan indeks `(user_id, updated_at)`, tetapi belum memiliki pilihan model. Tidak ada
tabel pesan terpisah; pesan dan state kerja tetap bersumber dari checkpoint.

Migrasi [f7b5d3a10c24](../app/database/migrations/versions/f7b5d3a10c24_add_ai_agent_thread_model_key.py)
menambahkan `model_key VARCHAR(64) NULL`. Baris lama dengan nilai kosong memakai
default konfigurasi yang tersedia. Migrasi sudah diterapkan pada development;
jalankan `python -m alembic upgrade head` pada instalasi lain.

`AI_AGENT_CHECKPOINT_PATH` pada [.env.example](../.env.example) mengatur SQLite
persisten; defaultnya `data/ai_agent/checkpoints.sqlite` di root backend. Path relatif
juga dihitung dari root backend. Gunakan path/volume yang tetap setelah restart.
Seluruh worker pada host yang sama harus membuka file yang sama. Metadata,
kepemilikan, pilihan model, dan hasil simpan yang sudah commit berasal dari MySQL.
Deployment lintas host memerlukan checkpointer bersama; file lokal yang berbeda
tidak boleh dianggap sebagai satu penyimpanan sesi.

### Endpoint dan autentikasi

Semua endpoint memerlukan cookie login. Untuk `POST` dan `PATCH`, kirim origin
yang diizinkan dan `X-Requested-With: XMLHttpRequest`. Browser harus memakai
`credentials: "include"` atau `withCredentials: true`.

| Method | Path setelah `/api/v1/ai-agent` | Sukses |
| --- | --- | --- |
| GET | `/models` | 200: `items`, `default_model_key` |
| POST | `/threads` | 201: snapshot sesi |
| GET | `/threads?page=1&page_size=10` | 200: `items`, `page`, `page_size`, `total` |
| GET | `/threads/{thread_id}` | 200: snapshot dan riwayat |
| POST | `/threads/{thread_id}/actions` | 200: snapshot atau hasil persetujuan sebelumnya |
| PATCH | `/threads/{thread_id}/model` | 200: `thread_id`, `model_key`, `updated_at` |

Ada enam operasi HTTP pada lima path OpenAPI. Katalog hanya menampilkan pilihan
tunggal/gabungan dengan kredensial terkonfigurasi; ketersediaan ini belum menjamin
provider menerima kredensial atau ID model. `default_model_key` bernilai `null`
jika default belum tersedia. Detail provider dan API key tidak dikirim oleh endpoint
katalog. Request model yang tidak terdaftar mendapat 422; kredensial model kosong
mendapat 503. Riwayat hanya berisi sesi pemilik, diurutkan berdasarkan
`updated_at DESC, id DESC`. `page_size` dibatasi 1 sampai 100.

Semua nama field kontrak AI Agent memakai snake_case. Membuat sesi:

```json
{
  "message": "Pembelian peralatan Rp4.000.000 dibayar tunai Rp1.000.000 dan sisanya utang\nTagihan listrik Rp350.000\nPendapatan jasa tunai Rp1.250.000",
  "model_key": "gabungan"
}
```

Backend menghasilkan UUID `thread_id`; frontend tidak memasukkan pemilik atau ID
sesi pada body pembuatan. `model_key` boleh dihilangkan untuk menggunakan default.

### Aksi dan pergantian model

Body aksi berupa discriminated union berdasarkan `action`; field tambahan ditolak.
Gunakan ID transaksi dan versi dari snapshot terbaru, bukan indeks tampilan tabel.

```json
{
  "action": "clarify",
  "proposal_version": 1,
  "transaction_id": "UUID-transaksi-dari-snapshot",
  "answer": "Transfer dari Bank BCA"
}
```

Untuk pertanyaan domain, hilangkan `transaction_id`. Klarifikasi hanya mengubah
transaksi sasaran. Koreksi dapat mengubah sebagian dari deskripsi, tanggal, atau
seluruh daftar baris; field yang tidak dikirim mempertahankan nilai sebelumnya:

```json
{
  "action": "edit",
  "proposal_version": 2,
  "transaction_id": "UUID-transaksi-dari-snapshot",
  "changes": {
    "description": "Pembelian peralatan kantor",
    "transaction_date": "2026-11-30"
  }
}
```

Jika mengirim `changes.lines`, setiap baris berisi `account_code`, `debit`, dan
`credit`; jangan kirim field respons `account_name`. Backend menggabungkan koreksi
dan memvalidasinya pada node 4. Edit yang tidak seimbang mendapat 422 dengan
`issues` dan `snapshot`, serta mempertahankan usulan dan versi valid terakhir.
Minimal satu perubahan harus diisi dan nilai `null` ditolak.

Persetujuan dan pembatalan hanya menerima aksi serta versi:

```json
{"action": "approve", "proposal_version": 3}
```

```json
{"action": "cancel", "proposal_version": 3}
```

Persetujuan berarti menyimpan seluruh batch sebagai `DRAFT`. Pembatalan tersedia
pada ketiga interrupt (domain, klarifikasi transaksi, dan review). Sesi batal tetap
ada di riwayat. Edit, approve, dan cancel tidak memerlukan panggilan provider baru.

Pergantian model memakai `PATCH /threads/{thread_id}/model` dengan body
`{"model_key":"grok"}`. Pilihan disimpan di MySQL, berlaku untuk pemrosesan
berikutnya, dan tidak menaikkan versi usulan. Model asal setiap transaksi tetap ada
di `llm_origins`. Sesi selesai atau sesi yang sedang dikunci proses lain mendapat
409. Versi naik ketika usulan atau kebutuhan klarifikasi berubah.

### Snapshot dan error

Snapshot memiliki `thread_id`, `title`, `status`, `model_key`, timestamp UTC,
`proposal_version`, `can_approve`, `messages`, `transactions`, `saved_journals`,
`domain_question`, `waiting_for`, dan `can_retry`. Pesan tetap memakai `role` dan
`content` seperti kontrak graph; graph belum menyediakan ID pesan terpisah.

Setiap transaksi berisi identitas stabil, deskripsi, tanggal, status, baris jurnal,
`total_debit`, `total_credit`, pertanyaan, kandidat akun per role, masalah validasi,
dan asal model. Uang dikirim sebagai string dua desimal. Transaksi yang belum
memiliki usulan mempunyai `lines: []` dan total `null`. Jika reklasifikasi gagal,
usulan valid sebelumnya tetap dapat ditampilkan; `status` dan `can_approve`
menentukan apakah usulan boleh disimpan. `line_index` pada masalah validator
mengikuti nomor baris 1-based dari service Jurnal.

`saved_journals` berupa daftar berikut, bukan dictionary internal graph:

```json
[
  {
    "transaction_id": "UUID-transaksi",
    "journal_id": 123,
    "transaction_code": "nomor-dari-service-jurnal"
  }
]
```

`can_approve` dihitung dari izin, versi aktif, batch valid, dan keadaan checkpoint.
Daftar riwayat hanya mengirim ringkasan, tanpa pesan atau tabel transaksi.

| Status | Kondisi |
| --- | --- |
| 401 | Cookie/sesi login tidak valid |
| 403 | Izin simpan atau kontrol request browser ditolak |
| 404 | Sesi tidak ditemukan atau bukan milik pengguna |
| 409 | Versi lama, aksi tidak sesuai state, atau sesi sedang diproses |
| 422 | Request, model/target transaksi, atau edit tidak valid |
| 503 / 504 | Provider tidak tersedia atau mengalami timeout/gangguan sementara |

Error service mempertahankan `detail` berupa string, ditambah `code`, `thread_id`
jika sesi sudah ada, dan `issues` bila relevan. Error validasi FastAPI tetap memakai
array `detail` seperti modul lain. Error edit dapat memuat `snapshot` terbaru.
Payload mentah provider dan API key tidak dikirim dalam error.

Jika provider gagal, buka kembali sesi melalui GET. Bila `can_retry: true`, panggil
`POST /threads/{thread_id}/actions?retry=true` **tanpa body**. Ini menjalankan
`WorkflowSession.retry` dengan checkpoint dan aksi yang telah diterima, bukan
mengirim jawaban pengguna dua kali. Pilihan model dapat diganti sebelum retry.
Retry tanpa proses gagal mendapat 409; kombinasi `retry=true` dan body mendapat
422. Opsi ini memakai endpoint actions yang sama; tidak menambah aksi atau route.

### Serialisasi dan simpan atomik

Service memakai MySQL `GET_LOCK` untuk seluruh operasi mutasi pada satu sesi,
termasuk pergantian model. Runner tidak mengambil lock kedua saat service sudah
memegangnya. Permintaan mutasi yang berbenturan langsung mendapat 409; persetujuan
menunggu maksimal 10 detik agar permintaan serentak dapat membaca hasil commit
pertama. Jika lock belum tersedia setelah batas tersebut, responsnya 409 dan klien
dapat mengirim ulang persetujuan yang sama.

Metadata pemilik dan model di-commit sebelum provider dipanggil. Persetujuan memakai
identitas `(thread_id, proposal_version)`. Service memeriksa hasil MySQL lebih dulu,
sehingga persetujuan berulang mengembalikan ID dan nomor jurnal yang sama tanpa
menjalankan ulang graph. Node 6 memvalidasi ulang tiap transaksi dan memanggil
`create_journal_batch(..., commit=False)`; hasil pemetaan, status `DRAFT_SAVED`,
header, dan detail jurnal di-commit bersama. Kegagalan satu item me-rollback batch.
MySQL tetap menjadi sumber status akhir jika checkpoint tertinggal setelah commit.

### Berkas implementasi dan verifikasi tahap 3

- [schemas.py](../app/services/ai_agent/schemas.py), [service.py](../app/services/ai_agent/service.py),
  [controller.py](../app/services/ai_agent/controller.py), dan [router.py](../app/services/ai_agent/router.py):
  kontrak HTTP, kepemilikan, normalisasi snapshot, model sesi, recovery, dan enam operasi API.
- [api.py](../app/api/v1/api.py): registrasi router satu kali.
- [ai_agent_thread.py](../app/database/models/ai_agent_thread.py) dan migrasi di atas:
  pilihan model per sesi tanpa tabel pesan tambahan.
- [config.py](../app/core/config.py), [.env.example](../.env.example), dan [.gitignore](../.gitignore):
  lokasi checkpoint persisten yang tidak dimasukkan ke version control.
- [workflow.py](../app/services/ai_agent/graph/workflow.py), [nodes.py](../app/services/ai_agent/graph/nodes.py),
  dan [tools.py](../app/services/ai_agent/tools.py): penggunaan lock bersama, cancel
  pada klarifikasi, review tanpa kredensial provider, serta indeks transaksi ketika validasi simpan gagal.
- [test_ai_agent_api.py](../tests/test_ai_agent_api.py) dan
  [test_ai_agent_service_database.py](../tests/test_ai_agent_service_database.py):
  pengujian HTTP/service dengan SDK terkontrol dan integrasi MySQL.

Perintah yang dijalankan (environment pengujian tidak mengubah `.env`):

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_ai_agent_api -q
.\.venv\Scripts\python.exe -m unittest tests.test_ai_agent_workflow tests.test_ai_agent_llm -q
.\.venv\Scripts\python.exe -c "import os,unittest; os.environ['RUN_AI_AGENT_DB_TEST']='1'; suite=unittest.defaultTestLoader.loadTestsFromNames(['tests.test_ai_agent_service_database','tests.test_ai_agent_database']); result=unittest.TextTestRunner(verbosity=2).run(suite); raise SystemExit(not result.wasSuccessful())"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m compileall -q app/services/ai_agent app/database/models/ai_agent_thread.py app/database/migrations/versions/f7b5d3a10c24_add_ai_agent_thread_model_key.py tests/test_ai_agent_api.py tests/test_ai_agent_service_database.py
```

| Pemeriksaan | Hasil |
| --- | --- |
| HTTP dan service tahap 3 | 10 tes lulus: auth, CSRF, OpenAPI, batch, switch model, edit, versi, cancel, kepemilikan, provider failure/retry, dan checkpoint tertinggal. |
| Workflow dan adapter tahap 1/2 | 22 lulus; 1 tes provider live dilewati pada run offline. |
| MySQL nyata di database sementara | 6 lulus: migrasi upgrade/downgrade, persetujuan serentak, model/lock antar koneksi, restart, rollback batch, retry simpan, akun nonaktif setelah review, serta skenario workflow lama. Database uji dihapus setelah selesai. |
| Migrasi development | Revisi `f7b5d3a10c24 (head)` telah diterapkan. |
| Seluruh backend sebelum penambahan satu tes klarifikasi gagal | 54 tes: 46 lulus, 7 dilewati, 1 kegagalan lama pada validasi password di `test_users`; rincian ketidaksesuaian fixture sudah dicatat pada hasil tahap 2. |
| Provider live pada audit awal | Gemini model lama mengembalikan `GoogleModelNotFoundError`; OpenAI mengembalikan `OpenAIAuthenticationError`. Lihat verifikasi Flash-Lite di bawah untuk hasil Gemini terbaru. xAI tidak tersedia dalam katalog lokal. |
| Kompilasi dan diagnostik editor | Tidak ada kesalahan pada berkas tahap 3 yang diperiksa. |

Suite backend penuh memakai perintah CORS sementara pada bagian tahap 2 di atas,
dengan warning schema SDK dibatasi pada level ERROR. Uji provider langsung memakai:

```powershell
.\.venv\Scripts\python.exe -c "import os,unittest; os.environ['RUN_AI_AGENT_LIVE_TEST']='1'; result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromName('tests.test_ai_agent_llm.LiveProviderTests')); raise SystemExit(not result.wasSuccessful())"
```

Cakupan jenis transaksi tetap mengikuti workflow tahap 1: peralatan, listrik, dan
pendapatan jasa. Tahap 3 menambahkan integrasi service/API; perluasan aturan transaksi
dan evaluasi akurasi akuntansi pada dataset nyata belum menjadi hasil pengujian ini.

## Verifikasi Gemini Flash-Lite, 30 November 2026

Konfigurasi lokal [.env](../.env), default [Settings](../app/core/config.py), dan
[.env.example](../.env.example) sekarang memakai:

```dotenv
AI_GEMINI_MODEL_ID=gemini-3.1-flash-lite
AI_LLM_TIMEOUT_SECONDS=60
AI_LLM_MAX_RETRIES=1
```

API key dipertahankan. Restart backend yang sudah berjalan agar cache konfigurasi
memuat model dan timeout baru. Pilihan `gemini` dan bagian Gemini pada profil
gabungan memakai ID baru; profil gabungan tetap membutuhkan akses OpenAI sesuai
konfigurasi node. Tidak ada perpindahan provider otomatis.

Uji langsung memakai SDK/LangChain nyata, data transaksi anonim, dan CoA fixture
terkontrol. Tidak ada jurnal yang ditulis ke database aplikasi selama smoke test.

| Tahap | Hasil | Durasi |
| --- | --- | --- |
| Respons teks sederhana | Lulus; model menghasilkan respons. | 3,43 detik |
| Ekstraksi JSON/Pydantic | Lulus; satu pendapatan jasa, nominal `100000.00`, pembayaran `CASH`, tanggal `2026-11-30`. | 2,23 detik |
| Tool pencarian akun CoA | Lulus; model membaca hasil tool dan memilih akun pendapatan `4001` serta kas `1001`. | 12,50 detik |

Durasi merupakan satu pengamatan, bukan jaminan latensi atau ketersediaan berikutnya.
Pengujian belum menilai akurasi pada seluruh variasi transaksi akuntansi atau CoA
produksi. Scope smoke test ini tidak mencakup OpenAI/xAI.

Regresi terkait AI Agent menjalankan 37 tes: 35 lulus dan 2 live test dilewati
pada run offline. Tiga tes baru memeriksa jadwal backoff/jitter yang dibatasi,
pemetaan 403/404/429/503/504 termasuk exception Google yang dibungkus LangChain,
serta larangan retry untuk kredit habis. Test Gemini live dijalankan terpisah dan
lulus ketiga tahap di atas. Diagnostik editor tidak menemukan kesalahan.

Perintah yang dijalankan:

```powershell
.\.venv\Scripts\python.exe -c "import logging,unittest; logging.getLogger('langchain_google_genai._function_utils').setLevel(logging.ERROR); suite=unittest.defaultTestLoader.loadTestsFromNames(['tests.test_ai_agent_llm','tests.test_ai_agent_workflow','tests.test_ai_agent_api']); result=unittest.TextTestRunner(verbosity=1).run(suite); raise SystemExit(not result.wasSuccessful())"
.\.venv\Scripts\python.exe -c "import os,logging,unittest; os.environ['RUN_AI_GEMINI_LIVE_TEST']='1'; logging.getLogger('langchain_google_genai._function_utils').setLevel(logging.ERROR); suite=unittest.defaultTestLoader.loadTestsFromName('tests.test_ai_agent_llm.GeminiLiveSmokeTests'); result=unittest.TextTestRunner(verbosity=2).run(suite); raise SystemExit(not result.wasSuccessful())"
```

Tes SDK terkontrol memock waktu tidur agar regresi tidak menunggu retry nyata;
smoke test live menggunakan jeda retry produksi. Tidak ada pengujian ulang MySQL
atau perubahan migrasi pada pergantian model ini.

## Arti kegiatan transaksi dan pertanyaan klarifikasi

`TransactionFacts.kind` berarti kegiatan ekonomi yang dicatat, bukan cara bayar.
Contoh: membeli printer kantor termasuk pembelian peralatan; membayar PLN termasuk
tagihan listrik; menerima pembayaran atas jasa termasuk pendapatan jasa. Tunai,
transfer bank, atau belum dibayar disimpan terpisah dalam `payment`.

Workflow saat ini baru mendukung `EQUIPMENT`, `ELECTRICITY`, dan `REVENUE`.
`UNKNOWN` digunakan ketika kegiatannya belum jelas atau di luar cakupan tersebut.
Karena itu, pembayaran gaji, pembelian persediaan, dan setoran modal belum dapat
diolah hanya dengan mengubah gaya bahasa pengguna. Perluasan jenis transaksi
memerlukan aturan pembentukan jurnal tambahan.

Pertanyaan klarifikasi dibuat backend berdasarkan fakta yang kurang. Kalimat lama
"Mohon jelaskan jenis transaksi" telah diganti dengan pertanyaan dan contoh nyata:

> Bisa ceritakan transaksi ini untuk apa? Misalnya membeli peralatan kantor,
> membayar tagihan listrik, atau menerima pendapatan jasa. Saat ini saya baru bisa
> membuat jurnal untuk tiga kegiatan tersebut.

Jika kegiatan sudah dikenali, agen hanya menanyakan detail yang masih kurang.
Misalnya, untuk "Tagihan listrik Rp350.000", pertanyaannya adalah:

> Tagihan listriknya dibayar tunai, transfer bank, atau belum dibayar?

Pertanyaan pembayaran mengikuti konteks pembelian, tagihan, atau penerimaan
pendapatan. Chat batch memakai nomor urut dan cuplikan deskripsi agar mudah dibaca;
identitas stabil tetap dikirim pada `transactions[].transaction_id` untuk aksi API.
Prompt ekstraksi dan klarifikasi juga menjelaskan pemetaan kegiatan sehari-hari
ke kategori internal, serta melarang memaksakan kegiatan lain ke kategori yang ada.

Pengujian Gemini langsung mengenali pembelian printer sebagai `EQUIPMENT` tanpa
pertanyaan tambahan dan pembayaran gaji sebagai `UNKNOWN` dengan penjelasan
cakupan. Regresi workflow/API mencakup klarifikasi kegiatan tanpa mengulang nominal
dan cara bayar yang sudah diketahui. Tidak ada jurnal produksi yang disimpan pada
uji langsung tersebut. Restart backend dan gunakan sesi baru untuk melihat format
baru; pesan yang sudah tersimpan merupakan riwayat sesi sebelumnya.
