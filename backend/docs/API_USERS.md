# Dokumentasi API Manajemen Pengguna

Dokumentasi ini menjelaskan kontrak endpoint manajemen pengguna untuk frontend.
Seluruh endpoint Users hanya dapat diakses oleh pengguna dengan role `ADMIN` yang
memiliki sesi autentikasi aktif.

## 1. Informasi umum

- Base URL lokal: `http://127.0.0.1:8000`
- Base path API: `/api/v1`
- Base path Users: `/api/v1/users`
- Format request dan response: `application/json`
- Autentikasi: cookie `HttpOnly`
- Dokumentasi autentikasi: [API_AUTH.md](./API_AUTH.md)
- Swagger UI: `/docs`
- ReDoc: `/redoc`

Contoh konfigurasi frontend:

```js
const API_URL = "http://127.0.0.1:8000";
const API_V1 = `${API_URL}/api/v1`;
const USERS_API = `${API_V1}/users`;
```

## 2. Autentikasi dan authorization

Semua endpoint Users membutuhkan:

- Access cookie yang masih valid.
- Pengguna aktif dengan role `ADMIN`.
- `credentials: "include"` pada request browser.

Request tanpa sesi valid menghasilkan `401 Unauthorized`:

```json
{
  "detail": "Sesi autentikasi tidak valid."
}
```

Pengguna terautentikasi yang bukan `ADMIN` menghasilkan `403 Forbidden`:

```json
{
  "detail": "Peran pengguna tidak diizinkan."
}
```

Backend tidak menggunakan `Authorization: Bearer`. Token dikirim otomatis oleh
browser melalui cookie `HttpOnly`.

### Header operasi tulis

Semua request `POST`, `PUT`, dan `PATCH` wajib menyertakan:

```http
Content-Type: application/json
X-Requested-With: XMLHttpRequest
```

Browser mengirim header `Origin` secara otomatis. Origin tersebut harus terdaftar
pada konfigurasi CORS backend. Request tulis tanpa origin yang diizinkan atau tanpa
`X-Requested-With` menghasilkan `403 Forbidden`:

```json
{
  "detail": "Origin atau header request tidak diizinkan."
}
```

## 3. Enum

### Role pengguna

| Nilai | Keterangan |
| --- | --- |
| `ADMIN` | Dapat mengelola seluruh pengguna |
| `ACCOUNTANT` | Tidak dapat mengakses endpoint Users |

### Status pengguna

| Nilai | Keterangan |
| --- | --- |
| `ACTIVE` | Pengguna dapat melakukan login dan menggunakan sesi |
| `INACTIVE` | Pengguna tidak dapat login; sesi aktifnya dicabut |

Nilai enum bersifat case-sensitive. Gunakan huruf kapital seperti pada tabel.

## 4. Model respons pengguna

| Field | Tipe | Keterangan |
| --- | --- | --- |
| `id` | `integer` | ID unik pengguna |
| `name` | `string` | Nama pengguna, maksimal 100 karakter |
| `email` | `string` | Email pengguna yang telah dinormalisasi |
| `role` | `ADMIN \| ACCOUNTANT` | Role pengguna |
| `status` | `ACTIVE \| INACTIVE` | Status pengguna |
| `createdAt` | `string` | Waktu pembuatan dalam format datetime ISO 8601 UTC |
| `updatedAt` | `string` | Waktu perubahan terakhir dalam format datetime ISO 8601 UTC |

Contoh:

```json
{
  "id": 3,
  "name": "Budi Santoso",
  "email": "budi@example.com",
  "role": "ACCOUNTANT",
  "status": "ACTIVE",
  "createdAt": "2026-11-19T01:30:00Z",
  "updatedAt": "2026-11-19T01:30:00Z"
}
```

Response tidak pernah menyertakan `password` atau `password_hash`.

## 5. Ringkasan endpoint

| Method | Endpoint | Fungsi | Status sukses |
| --- | --- | --- | --- |
| `GET` | `/api/v1/users` | Daftar, filter, dan pagination pengguna | `200 OK` |
| `GET` | `/api/v1/users/{user_id}` | Detail satu pengguna | `200 OK` |
| `POST` | `/api/v1/users` | Membuat pengguna baru | `201 Created` |
| `PUT` | `/api/v1/users/{user_id}` | Mengganti profil, role, dan status | `200 OK` |
| `PATCH` | `/api/v1/users/{user_id}/status` | Mengubah status pengguna | `200 OK` |

API saat ini tidak menyediakan endpoint `DELETE`. Penonaktifan akun dilakukan
melalui `PATCH /api/v1/users/{user_id}/status` agar referensi data seperti
`journals.created_by` tetap terjaga.

## 6. Mengambil daftar pengguna

### `GET /api/v1/users`

Mengambil daftar pengguna berdasarkan ID secara ascending. Endpoint mendukung
pencarian, filter, dan pagination.

Query parameter:

| Parameter | Tipe | Default | Aturan |
| --- | --- | --- | --- |
| `search` | `string` | Tidak ada | Mencari sebagian nama atau email, maksimal 150 karakter |
| `role` | `string` | `ALL` | `ALL`, `ADMIN`, atau `ACCOUNTANT` |
| `status` | `string` | `ALL` | `ALL`, `ACTIVE`, atau `INACTIVE` |
| `page` | `integer` | `1` | Minimal 1 |
| `pageSize` | `integer` | `10` | Rentang 1–100 |

Contoh request:

```http
GET /api/v1/users?search=budi&role=ACCOUNTANT&status=ACTIVE&page=1&pageSize=10
```

Contoh frontend:

```js
const params = new URLSearchParams({
  search: "budi",
  role: "ACCOUNTANT",
  status: "ACTIVE",
  page: "1",
  pageSize: "10"
});

const response = await fetch(`${USERS_API}?${params}`, {
  method: "GET",
  credentials: "include"
});
```

Response `200 OK`:

```json
{
  "items": [
    {
      "id": 3,
      "name": "Budi Santoso",
      "email": "budi@example.com",
      "role": "ACCOUNTANT",
      "status": "ACTIVE",
      "createdAt": "2026-11-19T01:30:00Z",
      "updatedAt": "2026-11-19T01:30:00Z"
    }
  ],
  "total": 1,
  "page": 1,
  "pageSize": 10,
  "totalPages": 1
}
```

Keterangan pagination:

- `total` adalah jumlah seluruh pengguna yang cocok dengan filter.
- `totalPages` selalu minimal `1`, termasuk ketika hasil kosong.
- Jika `page` melebihi halaman terakhir, backend mengembalikan halaman terakhir
  sebagai nilai `page` efektif.
- Ketika hasil kosong, `page` dan `totalPages` bernilai `1`, sedangkan `items`
  berupa array kosong.

## 7. Mengambil detail pengguna

### `GET /api/v1/users/{user_id}`

Mengambil satu pengguna berdasarkan ID.

```js
const response = await fetch(`${USERS_API}/3`, {
  method: "GET",
  credentials: "include"
});
```

Response sukses `200 OK` menggunakan model respons pengguna.

Jika pengguna tidak ditemukan, response adalah `404 Not Found`:

```json
{
  "detail": "Pengguna tidak ditemukan."
}
```

`user_id` harus berupa integer positif. Nilai nol, negatif, atau bukan integer
menghasilkan `422 Unprocessable Entity`.

## 8. Membuat pengguna

### `POST /api/v1/users`

Membuat pengguna baru dengan status awal `ACTIVE`.

Request body:

| Field | Tipe | Wajib | Aturan |
| --- | --- | --- | --- |
| `name` | `string` | Ya | 1–100 karakter setelah whitespace luar dihapus |
| `email` | `string` | Ya | Email valid, maksimal 150 karakter, harus unik |
| `password` | `string` | Ya | 15–256 karakter |
| `role` | `string` | Ya | `ADMIN` atau `ACCOUNTANT` |

Field tambahan ditolak. Email di-trim dan diubah menjadi huruf kecil sebelum
disimpan. Password di-hash oleh backend dan tidak dikembalikan pada response.

```js
const response = await fetch(USERS_API, {
  method: "POST",
  credentials: "include",
  headers: {
    "Content-Type": "application/json",
    "X-Requested-With": "XMLHttpRequest"
  },
  body: JSON.stringify({
    name: "Budi Santoso",
    email: "budi@example.com",
    password: "Password-kuat-123",
    role: "ACCOUNTANT"
  })
});
```

Response sukses `201 Created` menggunakan model respons pengguna dengan status
`ACTIVE`.

Email yang sudah digunakan menghasilkan `409 Conflict`, termasuk ketika dua
request bersamaan mencoba membuat email yang sama:

```json
{
  "detail": "Email sudah digunakan."
}
```

> Endpoint create menerima password hingga 256 karakter. Schema login Auth saat
> ini masih menerima maksimal 128 karakter. Sampai batas login diselaraskan,
> gunakan password sepanjang 15–128 karakter agar akun dapat melakukan login.

## 9. Memperbarui pengguna

### `PUT /api/v1/users/{user_id}`

Mengganti nama, email, role, dan status pengguna. Request bersifat full replacement,
sehingga seluruh field berikut wajib dikirim.

| Field | Tipe | Wajib | Aturan |
| --- | --- | --- | --- |
| `name` | `string` | Ya | 1–100 karakter |
| `email` | `string` | Ya | Email valid, maksimal 150 karakter, harus unik |
| `role` | `string` | Ya | `ADMIN` atau `ACCOUNTANT` |
| `status` | `string` | Ya | `ACTIVE` atau `INACTIVE` |

```js
const response = await fetch(`${USERS_API}/3`, {
  method: "PUT",
  credentials: "include",
  headers: {
    "Content-Type": "application/json",
    "X-Requested-With": "XMLHttpRequest"
  },
  body: JSON.stringify({
    name: "Budi Santoso",
    email: "budi.baru@example.com",
    role: "ACCOUNTANT",
    status: "ACTIVE"
  })
});
```

Response sukses `200 OK` menggunakan model pengguna terbaru.

### Aturan perubahan akun

Backend menolak perubahan dengan `409 Conflict` apabila:

- Admin mencoba menonaktifkan akun yang sedang digunakannya sendiri.
- Admin mencoba menurunkan role akun yang sedang digunakannya sendiri.
- Perubahan akan menyebabkan sistem tidak memiliki Admin aktif.
- Email baru sudah digunakan pengguna lain.

Contoh perlindungan akun sendiri:

```json
{
  "detail": "Admin tidak dapat menonaktifkan atau menurunkan role akunnya sendiri."
}
```

Contoh perlindungan Admin terakhir:

```json
{
  "detail": "Sistem harus memiliki minimal satu Admin aktif."
}
```

### Pencabutan sesi

Seluruh sesi aktif milik pengguna otomatis dicabut jika:

- Email berubah.
- Role berubah.
- Status berubah dari `ACTIVE` menjadi `INACTIVE`.

Jika Admin mengubah emailnya sendiri tanpa mengubah role/status, response update
tetap berhasil tetapi sesi Admin tersebut dicabut. Request berikutnya akan
menghasilkan `401` dan Admin harus login kembali menggunakan email baru.

Perubahan nama saja tidak mencabut sesi.

## 10. Mengubah status pengguna

### `PATCH /api/v1/users/{user_id}/status`

Mengaktifkan atau menonaktifkan pengguna tanpa mengirim profil lengkap.

Request body hanya boleh memiliki satu field:

```json
{
  "status": "INACTIVE"
}
```

Contoh frontend:

```js
const response = await fetch(`${USERS_API}/3/status`, {
  method: "PATCH",
  credentials: "include",
  headers: {
    "Content-Type": "application/json",
    "X-Requested-With": "XMLHttpRequest"
  },
  body: JSON.stringify({ status: "INACTIVE" })
});
```

Response sukses `200 OK` menggunakan model pengguna terbaru.

Penonaktifan pengguna:

- Mempertahankan baris pengguna pada database.
- Mempertahankan referensi seperti `journals.created_by`.
- Mencabut seluruh sesi aktif pengguna.
- Mencegah pengguna melakukan login.

Pengguna yang diaktifkan kembali tidak memperoleh sesi secara otomatis. Pengguna
harus login kembali untuk membuat sesi baru.

Perlindungan akun Admin sendiri dan Admin aktif terakhir juga berlaku pada endpoint
ini.

## 11. Status HTTP dan error

| Status | Kondisi |
| --- | --- |
| `200` | GET, PUT, atau PATCH berhasil |
| `201` | Pengguna berhasil dibuat |
| `401` | Sesi tidak tersedia, tidak valid, kedaluwarsa, atau sudah dicabut |
| `403` | Role bukan ADMIN atau proteksi origin/header gagal |
| `404` | Pengguna tidak ditemukan |
| `409` | Email duplikat atau melanggar perlindungan Admin |
| `422` | Body, path, atau query parameter tidak valid |

Error bisnis menggunakan string pada `detail`:

```json
{
  "detail": "Email sudah digunakan."
}
```

Error validasi menggunakan array:

```json
{
  "detail": [
    {
      "type": "string_too_short",
      "loc": ["body", "password"],
      "msg": "String should have at least 15 characters"
    }
  ]
}
```

Nilai password dihapus dari response error validasi.

## 12. Helper frontend

Helper sederhana berikut memasang cookie dan header request tulis. Untuk aplikasi
produksi, integrasikan helper ini dengan mekanisme automatic refresh yang dijelaskan
pada [API_AUTH.md](./API_AUTH.md).

```js
const API_URL = "http://127.0.0.1:8000";
const API_V1 = `${API_URL}/api/v1`;
const UNSAFE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

async function apiRequest(path, options = {}) {
  const method = (options.method ?? "GET").toUpperCase();
  const headers = new Headers(options.headers);

  if (UNSAFE_METHODS.has(method)) {
    headers.set("X-Requested-With", "XMLHttpRequest");
  }
  if (options.body !== undefined && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_V1}${path}`, {
    ...options,
    method,
    headers,
    credentials: "include"
  });

  const data = response.status === 204
    ? null
    : await response.json().catch(() => null);

  if (!response.ok) {
    const message = typeof data?.detail === "string"
      ? data.detail
      : Array.isArray(data?.detail)
        ? data.detail.map((item) => item.msg).filter(Boolean).join("; ")
        : `Request gagal (${response.status})`;
    const error = new Error(message);
    error.status = response.status;
    error.data = data;
    throw error;
  }

  return data;
}
```

Contoh penggunaan:

```js
const users = await apiRequest(
  "/users?search=&role=ALL&status=ALL&page=1&pageSize=10"
);

const createdUser = await apiRequest("/users", {
  method: "POST",
  body: JSON.stringify({
    name: "Budi Santoso",
    email: "budi@example.com",
    password: "Password-kuat-123",
    role: "ACCOUNTANT"
  })
});
```

## 13. TypeScript contract

```ts
export type UserRole = "ADMIN" | "ACCOUNTANT";
export type UserStatus = "ACTIVE" | "INACTIVE";

export interface User {
  id: number;
  name: string;
  email: string;
  role: UserRole;
  status: UserStatus;
  createdAt: string;
  updatedAt: string;
}

export interface UserFilters {
  search: string;
  role: "ALL" | UserRole;
  status: "ALL" | UserStatus;
  page: number;
  pageSize: number;
}

export interface UserListResponse {
  items: User[];
  total: number;
  page: number;
  pageSize: number;
  totalPages: number;
}

export interface CreateUserPayload {
  name: string;
  email: string;
  password: string;
  role: UserRole;
}

export interface UpdateUserPayload {
  name: string;
  email: string;
  role: UserRole;
  status: UserStatus;
}

export interface UpdateUserStatusPayload {
  status: UserStatus;
}
```

## 14. Catatan integrasi frontend

- Gunakan API client yang mengirim `credentials: "include"`.
- API client untuk request tulis harus memasang `X-Requested-With`.
- Jangan menyimpan token pada `localStorage` atau `sessionStorage`.
- Jangan mengirim atau menampilkan `password_hash`.
- Selaraskan validasi form password menjadi minimal 15 dan maksimal 256 karakter.
- Jangan mencoba automatic refresh untuk response `403` atau `409`.
- Jika update pengguna saat ini menyebabkan sesi sendiri dicabut, arahkan Admin ke
  halaman login setelah request berikutnya menerima `401`.
- Pembatasan menu Users pada frontend hanya untuk UX; backend tetap menjadi sumber
  keputusan authorization.
