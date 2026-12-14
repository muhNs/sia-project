# Dokumentasi API Chart of Accounts (COA)

Dokumentasi ini menjelaskan endpoint Chart of Accounts yang disediakan backend untuk digunakan oleh frontend.

## Informasi umum

- Base URL lokal: `http://127.0.0.1:8000`
- Base path API: `/api/v1`
- Base path COA: `/api/v1/coa`
- Content-Type request: `application/json`, kecuali impor yang memakai `multipart/form-data`
- Dokumentasi interaktif: `/docs`
- ReDoc: `/redoc`

Contoh URL lengkap:

```text
http://127.0.0.1:8000/api/v1/coa
```

Semua endpoint COA memerlukan cookie sesi `HttpOnly` dan peran `ADMIN` atau `ACCOUNTANT`. Frontend menggunakan `credentials: "include"`. Untuk request `POST`, `PUT`, dan `DELETE`, sertakan `Origin` yang diizinkan dan `X-Requested-With: XMLHttpRequest`.

## Model data akun

### Field request dan response

| Field | Tipe | Wajib | Keterangan |
| --- | --- | --- | --- |
| `kode_akun` | `string` | Ya | Kode akun unik, panjang 1–20 karakter. Digunakan sebagai identifier pada URL. |
| `nama_akun` | `string` | Ya | Nama akun, panjang 1–100 karakter. |
| `kategori_akun` | `string` | Ya | Salah satu: `ASSET`, `LIABILITY`, `EQUITY`, `REVENUE`, `EXPENSE`. |
| `subkategori_akun` | `string \| null` | Tidak | Subkategori akun, maksimal 100 karakter. Nilai default `null`. |
| `saldo_normal` | `string` | Ya | Salah satu: `DEBIT` atau `CREDIT`. |
| `status` | `string` | Ya | Salah satu: `ACTIVE` atau `INACTIVE`. |
| `created_at` | `datetime` | Response | Waktu pembuatan dalam format ISO 8601 UTC. |
| `updated_at` | `datetime` | Response | Waktu perubahan terakhir dalam format ISO 8601 UTC. |

Contoh payload akun:

```json
{
  "kode_akun": "1101",
  "nama_akun": "Kas",
  "kategori_akun": "ASSET",
  "subkategori_akun": "Aset Lancar",
  "saldo_normal": "DEBIT",
  "status": "ACTIVE"
}
```

## Endpoint

### Impor akun dari CSV atau Excel

`POST /api/v1/coa/import` menerima satu field form `file` berisi `.csv` UTF-8 (dengan atau tanpa BOM) atau `.xlsx`. Gunakan header `TYPE`, `KODE`, `AKUN`, atau alias `Kategori Akun`/`Tipe Akun`, `Kode Akun`, dan `Nama Akun`. Urutan kolom bebas. Baris kosong dilewati.

`TYPE` menerima `Aset`, `Liabilitas`, `Ekuitas`, `Income`/`Pendapatan`, dan `Cost`/`Beban`/`Biaya` tanpa membedakan kapitalisasi. Saldo normal ditentukan dari kategori; akun Ekuitas yang bernama Prive memakai `DEBIT`. Status akun baru `ACTIVE`.

Respons `201 Created` jika ada akun baru, atau `200 OK` jika semuanya sudah identik:

```json
{"created":80,"skipped":0}
```

Impor bersifat atomik. Kode berulang atau data tidak valid menghasilkan `422`; konflik dengan akun tersimpan menghasilkan `409`. Kesalahan file memakai `row: null` dan `field: "file"`. Kesalahan baris memakai nomor baris fisik mulai dari 1:

```json
{"detail":[{"row":4,"field":"TYPE","message":"Kategori akun tidak dikenali."}]}
```

Pada akun yang dilewati, status dan atribut lain tetap seperti semula. Unggah sebagai `FormData` tanpa mengatur header `Content-Type` secara manual agar browser mengisi boundary multipart.

### 1. Membuat akun

`POST /api/v1/coa`

Request body menggunakan seluruh field input akun. `kode_akun` harus unik.

Response sukses: `201 Created`

Contoh response:

```json
{
  "kode_akun": "1101",
  "nama_akun": "Kas",
  "kategori_akun": "ASSET",
  "subkategori_akun": "Aset Lancar",
  "saldo_normal": "DEBIT",
  "status": "ACTIVE",
  "created_at": "2026-11-10T08:00:00Z",
  "updated_at": "2026-11-10T08:00:00Z"
}
```

Contoh frontend:

```js
const response = await fetch(`${API_URL}/api/v1/coa`, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    kode_akun: "1101",
    nama_akun: "Kas",
    kategori_akun: "ASSET",
    subkategori_akun: "Aset Lancar",
    saldo_normal: "DEBIT",
    status: "ACTIVE"
  })
});

const account = await response.json();
```

### 2. Mengambil daftar akun

`GET /api/v1/coa`

Query parameter yang tersedia:

| Parameter | Tipe | Default | Keterangan |
| --- | --- | --- | --- |
| `search` | `string` | Tidak ada | Mencari berdasarkan `kode_akun` atau `nama_akun`. Maksimal 100 karakter. |
| `kategori_akun` | `string` | Tidak ada | Filter kategori akun. |
| `status` | `string` | Tidak ada | Filter status akun. |
| `page` | `integer` | `1` | Nomor halaman, minimal 1. |
| `page_size` | `integer` | `10` | Jumlah data per halaman, 1–100. |

Contoh request:

```text
GET /api/v1/coa?search=kas&kategori_akun=ASSET&status=ACTIVE&page=1&page_size=10
```

Response sukses: `200 OK`

```json
{
  "items": [
    {
      "kode_akun": "1101",
      "nama_akun": "Kas",
      "kategori_akun": "ASSET",
      "subkategori_akun": "Aset Lancar",
      "saldo_normal": "DEBIT",
      "status": "ACTIVE",
      "created_at": "2026-11-10T08:00:00Z",
      "updated_at": "2026-11-10T08:00:00Z"
    }
  ],
  "total": 1,
  "page": 1,
  "page_size": 10
}
```

Frontend dapat menentukan apakah masih ada halaman berikutnya dengan rumus:

```js
const hasNextPage = page * page_size < total;
```

### 3. Mengambil detail akun

`GET /api/v1/coa/{kode_akun}`

Contoh:

```text
GET /api/v1/coa/1101
```

Response sukses: `200 OK`, dengan bentuk response akun tunggal seperti pada endpoint create.

### 4. Memperbarui akun

`PUT /api/v1/coa/{kode_akun}`

`PUT` menggunakan full replacement: kirim seluruh field input akun, bukan hanya field yang berubah.

Contoh:

```text
PUT /api/v1/coa/1101
```

```json
{
  "kode_akun": "1101",
  "nama_akun": "Kas dan Setara Kas",
  "kategori_akun": "ASSET",
  "subkategori_akun": "Aset Lancar",
  "saldo_normal": "DEBIT",
  "status": "ACTIVE"
}
```

Response sukses: `200 OK`, dengan bentuk response akun tunggal.

Catatan aturan bisnis:

- `kode_akun` pada body boleh berbeda dari kode pada URL.
- Kode akun tidak dapat diubah jika akun sudah dirujuk detail jurnal.
- `kategori_akun` dan `saldo_normal` tidak dapat diubah jika akun sudah digunakan pada jurnal berstatus `POSTED`.

### 5. Menghapus akun

`DELETE /api/v1/coa/{kode_akun}`

Contoh:

```text
DELETE /api/v1/coa/1101
```

Response sukses: `204 No Content`. Tidak ada response body, sehingga frontend tidak perlu menjalankan `response.json()` setelah menerima status `204`.

Akun yang masih dirujuk oleh detail jurnal tidak dapat dihapus.

## Format error

Error validasi FastAPI/Pydantic umumnya menghasilkan `422 Unprocessable Entity`:

```json
{
  "detail": [
    {
      "type": "string_too_short",
      "loc": ["body", "nama_akun"],
      "msg": "String should have at least 1 character",
      "input": ""
    }
  ]
}
```

Error bisnis menggunakan bentuk berikut:

```json
{
  "detail": "Akun tidak ditemukan."
}
```

Status error yang perlu ditangani frontend:

| Status | Kondisi |
| --- | --- |
| `404` | Akun dengan `kode_akun` tersebut tidak ditemukan. |
| `409` | Konflik data, misalnya kode akun sudah digunakan atau akun masih dirujuk jurnal. |
| `422` | Payload atau query parameter tidak sesuai validasi. |
| `500` | Kesalahan internal server. |

Contoh helper sederhana untuk request:

```js
async function apiRequest(url, options = {}) {
  const response = await fetch(url, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options.headers ?? {})
    }
  });

  if (response.status === 204) return null;

  const data = await response.json();
  if (!response.ok) {
    throw new Error(
      typeof data.detail === "string" ? data.detail : "Request tidak valid"
    );
  }

  return data;
}
```

## CORS dan alamat frontend

Backend mengizinkan request browser dari origin berikut:

- `http://127.0.0.1:5173`
- `http://localhost:5173`
- `https://sia-azure.vercel.app`

Jika frontend dijalankan dari origin lain, origin tersebut perlu ditambahkan pada konfigurasi CORS di `app/main.py`.
