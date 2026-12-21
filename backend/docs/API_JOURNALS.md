# Dokumentasi API Jurnal Umum

Dokumentasi ini menjelaskan kontrak endpoint jurnal yang digunakan frontend,
meliputi daftar, detail, pembuatan batch draft, edit, hapus, posting, ekspor,
opsi akun, penomoran transaksi, idempotensi, autentikasi, dan format error.

## 1. Informasi umum

- Base URL lokal: `http://127.0.0.1:8000`
- Base path API: `/api/v1`
- Base path jurnal: `/api/v1/journals`
- Format request dan response: `application/json`
- Mekanisme autentikasi: cookie `HttpOnly`
- Role yang diizinkan: `ADMIN` dan `ACCOUNTANT`
- Dokumentasi interaktif: `/docs`
- ReDoc: `/redoc`

Contoh konfigurasi frontend:

```js
const API_URL = "http://127.0.0.1:8000";
const JOURNALS_API = `${API_URL}/api/v1/journals`;
```

Gunakan host yang konsisten selama development. Jika frontend dibuka melalui
`http://localhost:5173`, sebaiknya API juga dipanggil melalui `localhost`.

## 2. Autentikasi dan header wajib

Seluruh endpoint jurnal memerlukan sesi pengguna dengan role `ADMIN` atau
`ACCOUNTANT`. Backend membaca access token dari cookie `HttpOnly`, bukan dari
header `Authorization`.

Setiap request frontend harus menyertakan:

```js
credentials: "include"
```

Untuk request `POST`, `PUT`, dan `DELETE`, sertakan juga:

```http
X-Requested-With: XMLHttpRequest
```

Request dengan body JSON harus mengirim:

```http
Content-Type: application/json
```

Contoh helper:

```js
async function journalRequest(path, options = {}) {
  const response = await fetch(`${JOURNALS_API}${path}`, {
    ...options,
    credentials: "include",
    headers: {
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...(["POST", "PUT", "PATCH", "DELETE"].includes(options.method)
        ? { "X-Requested-With": "XMLHttpRequest" }
        : {}),
      ...(options.headers ?? {}),
    },
  });

  if (response.status === 204) return null;

  const data = await response.json();
  if (!response.ok) {
    const message = typeof data.detail === "string"
      ? data.detail
      : "Request jurnal tidak valid.";
    throw new Error(message);
  }
  return data;
}
```

## 3. Ringkasan endpoint

| Metode | Endpoint | Keterangan | Status sukses |
| --- | --- | --- | --- |
| `GET` | `/api/v1/journals` | Daftar jurnal, ringkasan status, dan total debit/kredit POSTED | `200 OK` |
| `GET` | `/api/v1/journals/export` | Seluruh jurnal yang cocok untuk ekspor CSV frontend | `200 OK` |
| `POST` | `/api/v1/journals/batch` | Membuat satu atau lebih draft secara atomik | `201 Created` |
| `GET` | `/api/v1/journals/{journal_id}` | Detail satu jurnal | `200 OK` |
| `PUT` | `/api/v1/journals/{journal_id}` | Mengubah jurnal umum berstatus draft | `200 OK` |
| `DELETE` | `/api/v1/journals/{journal_id}` | Menghapus jurnal umum berstatus draft | `204 No Content` |
| `POST` | `/api/v1/journals/{journal_id}/post` | Memposting jurnal umum | `200 OK` |
| `GET` | `/api/v1/coa/options` | Opsi akun untuk form jurnal | `200 OK` |

## 4. Model jurnal

### Header jurnal

| Field | Tipe | Keterangan |
| --- | --- | --- |
| `id` | `integer` | ID jurnal |
| `transactionCode` | `string` | Nomor jurnal manual atau otomatis |
| `transactionDate` | `string` | Tanggal transaksi, format `YYYY-MM-DD` |
| `description` | `string` | Deskripsi transaksi |
| `status` | `string` | `DRAFT` atau `POSTED` |
| `source` | `string` | `MANUAL` atau `AI_AGENT` |
| `type` | `string` | `GENERAL` atau `OPENING` |
| `createdBy` | `integer` | ID pengguna pembuat jurnal |
| `createdAt` | `string` | Timestamp pembuatan dalam UTC |
| `lines` | `array` | Detail debit dan kredit sesuai urutan input |

### Detail jurnal

| Field | Tipe | Keterangan |
| --- | --- | --- |
| `id` | `integer` | ID detail jurnal |
| `accountCode` | `string` | Kode akun pada Chart of Accounts |
| `accountName` | `string` | Nama akun |
| `debit` | `string` | Nominal debit dengan dua digit desimal |
| `credit` | `string` | Nominal kredit dengan dua digit desimal |

Contoh jurnal:

```json
{
  "id": 21,
  "transactionCode": "TRX-20261119-IN-00001",
  "transactionDate": "2026-11-17",
  "description": "Penerimaan pendapatan jasa melalui kas",
  "status": "DRAFT",
  "source": "MANUAL",
  "type": "GENERAL",
  "createdBy": 2,
  "createdAt": "2026-11-19T03:15:00Z",
  "lines": [
    {
      "id": 41,
      "accountCode": "1001",
      "accountName": "Kas",
      "debit": "1500000.00",
      "credit": "0.00"
    },
    {
      "id": 42,
      "accountCode": "4001",
      "accountName": "Pendapatan Jasa",
      "debit": "0.00",
      "credit": "1500000.00"
    }
  ]
}
```

Nominal uang selalu dikembalikan sebagai string desimal. Frontend dapat mengubahnya
menjadi representasi minor unit atau menggunakan library decimal. Hindari operasi
akuntansi menggunakan floating point secara langsung.

## 5. Aturan validasi jurnal

Setiap jurnal yang dibuat, diedit, atau diposting harus memenuhi aturan berikut:

- `transactionDate` harus berupa tanggal valid berformat `YYYY-MM-DD`.
- `description` wajib berisi teks dan maksimal 2.000 karakter.
- Setiap jurnal memiliki minimal 2 dan maksimal 200 baris.
- `accountCode` wajib merujuk akun yang tersedia dan berstatus `ACTIVE`.
- `accountCode` memiliki panjang maksimal 20 karakter.
- `debit` dan `credit` wajib dikirim sebagai string desimal nonnegatif.
- Nominal menerima maksimal 17 digit bulat dan 2 digit pecahan.
- Pada setiap baris, tepat satu sisi harus positif dan sisi lainnya harus nol.
- Satu `accountCode` tidak boleh digunakan pada sisi debit dan kredit dalam jurnal yang sama.
- Total debit harus sama persis dengan total kredit.
- Total debit dan kredit harus lebih besar dari nol.
- Field tambahan yang tidak tercantum dalam kontrak ditolak.

Contoh nominal yang valid:

```json
{
  "debit": "1500000.00",
  "credit": "0.00"
}
```

Nilai angka JSON seperti `1500000`, nilai negatif, lebih dari dua digit pecahan,
atau kedua sisi positif akan ditolak dengan `422 Unprocessable Content`.

## 6. Opsi akun jurnal

### `GET /api/v1/coa/options`

Mengambil opsi akun yang digunakan form jurnal. Secara default hanya akun berstatus
`ACTIVE` yang dikembalikan.

Query parameter:

| Parameter | Tipe | Default | Nilai |
| --- | --- | --- | --- |
| `status` | `string` | `ACTIVE` | `ACTIVE` atau `INACTIVE` |

Contoh request:

```http
GET /api/v1/coa/options?status=ACTIVE
```

Contoh response:

```json
[
  {
    "accountCode": "1001",
    "accountName": "Kas",
    "category": "ASSET",
    "normalBalance": "DEBIT",
    "status": "ACTIVE"
  }
]
```

Hasil diurutkan berdasarkan kode akun dan saat ini dibatasi maksimal 100 akun.

## 7. Daftar jurnal

### `GET /api/v1/journals`

Mengambil daftar jurnal dengan filter dan paginasi. Endpoint ini dapat menampilkan
jurnal `GENERAL` maupun `OPENING` milik semua pengguna yang dapat dibaca role
`ADMIN` dan `ACCOUNTANT`.

Query parameter:

| Parameter | Tipe | Default | Aturan |
| --- | --- | --- | --- |
| `search` | `string` | kosong | Maksimal 100 karakter |
| `date_from` | `date` | kosong | Tanggal transaksi minimum, inklusif |
| `date_to` | `date` | kosong | Tanggal transaksi maksimum, inklusif |
| `status` | `string` | kosong | `DRAFT` atau `POSTED` |
| `source` | `string` | kosong | `MANUAL` atau `AI_AGENT` |
| `account_code` | `string` | kosong | Maksimal 20 karakter |
| `page` | `integer` | `1` | Minimal `1` |
| `page_size` | `integer` | `10` | Rentang `1-100` |

`date_from` tidak boleh lebih besar daripada `date_to`. Pencarian `search`
mencocokkan nomor jurnal, deskripsi, kode akun, dan nama akun.

Filter `account_code` memilih jurnal yang memiliki setidaknya satu detail dengan
kode tersebut. Response tetap mengembalikan seluruh baris jurnal yang cocok, bukan
hanya baris akun yang digunakan sebagai filter.

Hasil diurutkan berdasarkan `transactionDate DESC`, kemudian `id DESC`.

`postedTotalDebit` dan `postedTotalCredit` adalah string desimal dengan dua angka pecahan. Server menjumlahkan seluruh baris jurnal POSTED dalam cakupan cabang dan filter aktif sebelum paginasi. Filter akun memilih jurnal utuh. Jika filter statusnya `DRAFT` atau tidak ada jurnal POSTED yang cocok, kedua total bernilai `"0.00"`.

Contoh request:

```http
GET /api/v1/journals?search=pendapatan&date_from=2026-11-01&date_to=2026-11-30&status=DRAFT&source=MANUAL&account_code=1001&page=1&page_size=10
```

Contoh response:

```json
{
  "items": [
    {
      "id": 21,
      "transactionCode": "TRX-20261119-IN-00001",
      "transactionDate": "2026-11-17",
      "description": "Penerimaan pendapatan jasa melalui kas",
      "status": "DRAFT",
      "source": "MANUAL",
      "type": "GENERAL",
      "createdBy": 2,
      "createdAt": "2026-11-19T03:15:00Z",
      "lines": [
        {
          "id": 41,
          "accountCode": "1001",
          "accountName": "Kas",
          "debit": "1500000.00",
          "credit": "0.00"
        },
        {
          "id": 42,
          "accountCode": "4001",
          "accountName": "Pendapatan Jasa",
          "debit": "0.00",
          "credit": "1500000.00"
        }
      ]
    }
  ],
  "total": 1,
  "page": 1,
  "pageSize": 10,
  "draftCount": 1,
  "postedCount": 0,
  "postedTotalDebit": "0.00",
  "postedTotalCredit": "0.00"
}
```

`draftCount` dan `postedCount` dihitung dari seluruh jurnal yang cocok dengan
filter sebelum paginasi. Jika filter `status=DRAFT` digunakan, `postedCount`
akan bernilai `0`.

## 8. Detail jurnal

### `GET /api/v1/journals/{journal_id}`

Mengambil satu jurnal beserta seluruh detailnya menurut urutan baris.

Contoh request:

```http
GET /api/v1/journals/21
```

Response sukses menggunakan model jurnal pada bagian 4. ID harus berupa integer
minimal `1`. Jurnal yang tidak ditemukan menghasilkan `404 Not Found`.

## 9. Membuat batch draft

### `POST /api/v1/journals/batch`

Membuat 1 sampai 100 jurnal draft dalam satu transaksi database. Jika satu jurnal
gagal, seluruh batch dibatalkan.

Header tambahan wajib:

```http
Idempotency-Key: 7ae64556-bb13-4aac-9914-bb3fa287642e
```

`Idempotency-Key` memiliki panjang maksimal 128 karakter. Gunakan satu kunci stabil
untuk satu kali aksi simpan frontend dan pertahankan kunci tersebut ketika request
diulang akibat timeout atau gangguan jaringan.

### Request jurnal manual

```json
{
  "journals": [
    {
      "transactionCode": "",
      "transactionDate": "2026-11-17",
      "description": "Penerimaan pendapatan jasa melalui kas",
      "lines": [
        {
          "accountCode": "1001",
          "debit": "1500000.00",
          "credit": "0.00"
        },
        {
          "accountCode": "4001",
          "debit": "0.00",
          "credit": "1500000.00"
        }
      ]
    }
  ],
  "type": "GENERAL",
  "source": "MANUAL"
}
```

`type` dan `source` boleh tidak dikirim. Nilai default masing-masing adalah
`GENERAL` dan `MANUAL`. Endpoint ini hanya dapat membuat jurnal `GENERAL`.

`transactionCode` memiliki dua perilaku:

- String kosong meminta nomor otomatis dari server.
- String berisi nomor meminta nomor manual. Nomor dinormalisasi menjadi huruf besar,
  maksimal 30 karakter, dan harus unik.

### Request jurnal dari AI Agent

Untuk sumber `AI_AGENT`, `proposalId` dan `proposalVersion` wajib dikirim:

```json
{
  "journals": [
    {
      "transactionCode": "",
      "transactionDate": "2026-11-17",
      "description": "Pembayaran internet kantor melalui kas",
      "lines": [
        {
          "accountCode": "5001",
          "debit": "750000.00",
          "credit": "0.00"
        },
        {
          "accountCode": "1001",
          "debit": "0.00",
          "credit": "750000.00"
        }
      ]
    }
  ],
  "type": "GENERAL",
  "source": "AI_AGENT",
  "proposalId": "proposal-20261119-001",
  "proposalVersion": 1
}
```

### Response

```json
{
  "created": 1,
  "journalIds": [21],
  "transactionCodes": ["TRX-20261119-IN-00001"]
}
```

Urutan `journalIds` dan `transactionCodes` sama dengan urutan input `journals`.

### Perilaku idempotensi

- Kunci dicakup berdasarkan pengguna dan operasi pembuatan batch.
- Kunci dan payload yang sama mengembalikan response sukses awal dengan status
  `201 Created` tanpa membuat jurnal tambahan.
- Kunci yang sama dengan payload berbeda menghasilkan `409 Conflict`.
- Request serentak dengan kunci yang sama hanya dapat menghasilkan satu batch.
- Jika batch gagal validasi dan di-rollback, tidak ada jurnal atau klaim kunci
  parsial yang disimpan.

## 10. Penomoran otomatis

Format nomor otomatis:

```text
TRX-YYYYMMDD-TIPE-NNNNN
```

Contoh:

```text
TRX-20261119-IN-00001
```

Segmen tanggal menggunakan tanggal pembuatan di server pada zona waktu bisnis,
default `Asia/Jakarta`, bukan `transactionDate`. Nomor urut memiliki minimal lima
digit dan dialokasikan secara atomik per tanggal pembuatan serta tipe.

Tipe nomor ditentukan dari mutasi bersih akun kas/bank yang dikonfigurasi melalui
`JOURNAL_CASH_BANK_ACCOUNT_CODES`:

| Tipe | Kondisi |
| --- | --- |
| `TRF` | Semua baris adalah akun kas/bank dan ada akun berbeda dengan mutasi berlawanan |
| `IN` | Ada mutasi bersih kas/bank positif dan tidak ada yang negatif |
| `OUT` | Ada mutasi bersih kas/bank negatif dan tidak ada yang positif |
| `GEN` | Transaksi lainnya, termasuk nonkas atau mutasi campuran |

Nomor otomatis tetap dipertahankan ketika draft diedit, meskipun tanggal transaksi
atau akun berubah. Nomor manual dapat diubah selama jurnal masih draft.

## 11. Mengedit draft

### `PUT /api/v1/journals/{journal_id}`

Mengganti header dan seluruh detail jurnal draft. Request body menggunakan satu
`JournalDraftPayload`, bukan wrapper `journals`.

```json
{
  "transactionCode": "MANUAL-2026-0021",
  "transactionDate": "2026-11-18",
  "description": "Deskripsi transaksi setelah koreksi",
  "lines": [
    {
      "accountCode": "5001",
      "debit": "800000.00",
      "credit": "0.00"
    },
    {
      "accountCode": "1001",
      "debit": "0.00",
      "credit": "800000.00"
    }
  ]
}
```

Aturan edit:

- Hanya jurnal `GENERAL` berstatus `DRAFT` yang dapat diedit.
- `ADMIN` dapat mengedit jurnal umum milik pengguna mana pun.
- `ACCOUNTANT` hanya dapat mengedit jurnal umum yang dibuatnya sendiri.
- Seluruh akun dan keseimbangan divalidasi ulang.
- Untuk nomor manual, `transactionCode` wajib berisi nilai unik.
- Untuk nomor otomatis, nilai `transactionCode` pada body tidak mengubah nomor
  yang telah diterbitkan.
- Response berisi model jurnal terbaru.

Jurnal `POSTED` menghasilkan `409 Conflict`.

## 12. Menghapus draft

### `DELETE /api/v1/journals/{journal_id}`

Menghapus header dan seluruh detail jurnal dalam satu transaksi.

Aturan hapus:

- Hanya jurnal `GENERAL` berstatus `DRAFT` yang dapat dihapus.
- `ADMIN` dapat menghapus jurnal umum milik pengguna mana pun.
- `ACCOUNTANT` hanya dapat menghapus jurnal umum yang dibuatnya sendiri.
- Kemajuan counter nomor otomatis tidak dikurangi atau digunakan kembali.

Response sukses:

```http
204 No Content
```

Jangan memanggil `response.json()` untuk response `204`.

## 13. Memposting jurnal

### `POST /api/v1/journals/{journal_id}/post`

Mengubah status jurnal umum dari `DRAFT` menjadi `POSTED`.

```js
const journal = await journalRequest(`/21/post`, {
  method: "POST",
});
```

Aturan posting:

- Hanya jurnal `GENERAL` yang dapat diposting melalui endpoint ini.
- `ADMIN` dapat memposting jurnal umum milik pengguna mana pun.
- `ACCOUNTANT` hanya dapat memposting jurnal umum yang dibuatnya sendiri.
- Akun aktif, detail, dan keseimbangan diperiksa kembali sebelum posting.
- Posting jurnal yang sudah `POSTED` bersifat idempotent dan mengembalikan jurnal
  yang sama dengan status `200 OK`.
- Detail jurnal posted menjadi sumber pembacaan ledger dan laporan.

Response sukses menggunakan model jurnal dengan `status: "POSTED"`.

## 14. Ekspor jurnal

### `GET /api/v1/journals/export`

Mengambil seluruh jurnal yang cocok dengan filter dalam bentuk JSON. Frontend
mengubah response ini menjadi CSV.

Endpoint menerima filter yang sama dengan endpoint daftar:

- `search`
- `date_from`
- `date_to`
- `status`
- `source`
- `account_code`

Parameter `page` dan `page_size` diterima karena menggunakan model query yang sama,
tetapi tidak membatasi hasil ekspor.

Contoh request:

```http
GET /api/v1/journals/export?date_from=2026-11-01&date_to=2026-11-30&status=POSTED
```

Contoh response:

```json
[
  {
    "id": 21,
    "transactionCode": "TRX-20261119-IN-00001",
    "transactionDate": "2026-11-17",
    "description": "Penerimaan pendapatan jasa melalui kas",
    "status": "POSTED",
    "source": "MANUAL",
    "type": "GENERAL",
    "createdBy": 2,
    "createdAt": "2026-11-19T03:15:00Z",
    "lines": [
      {
        "id": 41,
        "accountCode": "1001",
        "accountName": "Kas",
        "debit": "1500000.00",
        "credit": "0.00"
      },
      {
        "id": 42,
        "accountCode": "4001",
        "accountName": "Pendapatan Jasa",
        "debit": "0.00",
        "credit": "1500000.00"
      }
    ]
  }
]
```

Urutan hasil sama dengan endpoint daftar: tanggal transaksi terbaru, kemudian ID
terbesar.

## 15. Otorisasi

| Operasi | `ADMIN` | `ACCOUNTANT` |
| --- | --- | --- |
| Daftar, detail, ekspor | Semua jurnal yang cocok | Semua jurnal yang cocok |
| Membuat jurnal | Diizinkan | Diizinkan |
| Edit jurnal `GENERAL` draft | Semua pemilik | Hanya milik sendiri |
| Hapus jurnal `GENERAL` draft | Semua pemilik | Hanya milik sendiri |
| Posting jurnal `GENERAL` | Semua pemilik | Hanya milik sendiri |
| Mengelola jurnal `OPENING` | Tidak melalui endpoint mutasi jurnal umum | Tidak melalui endpoint mutasi jurnal umum |

Pemeriksaan kepemilikan menggunakan field `createdBy` yang ditetapkan backend dari
sesi pengguna. Frontend tidak mengirim `createdBy` ketika membuat jurnal.

## 16. Format error

Error bisnis dikembalikan sebagai string pada `detail`:

```json
{
  "detail": "Hanya jurnal DRAFT yang dapat diedit."
}
```

Error validasi struktur Pydantic biasanya berupa array:

```json
{
  "detail": [
    {
      "type": "string_too_long",
      "loc": ["body", "journals", 0, "description"],
      "msg": "String should have at most 2000 characters"
    }
  ]
}
```

| Status | Kondisi umum |
| --- | --- |
| `401 Unauthorized` | Cookie akses tidak ada, kedaluwarsa, atau sesi tidak valid |
| `403 Forbidden` | Role tidak diizinkan, origin/header mutasi salah, atau accountant bukan pemilik |
| `404 Not Found` | Jurnal tidak ditemukan |
| `409 Conflict` | Status jurnal terkunci, nomor duplikat, benturan idempotensi, atau data berubah serentak |
| `422 Unprocessable Content` | Struktur request, tanggal, nominal, akun, atau keseimbangan tidak valid |

Contoh error keseimbangan:

```json
{
  "detail": "Total debit dan kredit harus positif dan sama persis."
}
```

Pada batch, pesan error dapat menyertakan indeks jurnal dan baris:

```json
{
  "detail": "Jurnal 2, baris 1: akun 9999 tidak ditemukan atau nonaktif."
}
```

## 17. Konfigurasi backend

Konfigurasi terkait jurnal:

```env
BUSINESS_TIMEZONE=Asia/Jakarta
JOURNAL_CASH_BANK_ACCOUNT_CODES=["1001"]
```

Tambahkan seluruh kode akun kas dan bank perusahaan pada
`JOURNAL_CASH_BANK_ACCOUNT_CODES`. Contoh:

```env
JOURNAL_CASH_BANK_ACCOUNT_CODES=["1001","1002","1003"]
```

Perubahan daftar tersebut memengaruhi klasifikasi nomor otomatis jurnal baru.
Nomor jurnal yang sudah diterbitkan tidak berubah.

## 18. Alur frontend yang disarankan

### Membuka halaman jurnal

1. Ambil opsi akun aktif dari `GET /api/v1/coa/options?status=ACTIVE`.
2. Ambil daftar jurnal sesuai filter aktif.
3. Simpan `page`, `pageSize`, dan filter dalam state atau URL.

### Menyimpan batch

1. Bentuk payload menggunakan `accountCode` dan nominal string desimal.
2. Buat satu UUID sebagai `Idempotency-Key`.
3. Pertahankan UUID tersebut selama retry untuk aksi simpan yang sama.
4. Jika response `201`, gunakan `journalIds` dan `transactionCodes` sesuai urutan
   input.
5. Buat UUID baru hanya untuk aksi simpan baru atau payload yang memang diubah.

### Menangani sesi kedaluwarsa

1. Jika request menerima `401`, panggil endpoint refresh satu kali.
2. Jika refresh berhasil, ulangi request awal satu kali.
3. Untuk retry batch, gunakan kembali `Idempotency-Key` yang sama.
4. Jika refresh gagal, arahkan pengguna ke halaman login.

### Ekspor CSV

1. Panggil endpoint ekspor menggunakan filter aktif tanpa mengandalkan halaman
   yang sedang terlihat.
2. Bentuk satu baris CSV untuk setiap item dalam `lines`.
3. Perlakukan `debit` dan `credit` sebagai string desimal agar presisi tetap terjaga.

