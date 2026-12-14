# Dokumentasi API Authentication dan Authorization

Dokumentasi ini menjelaskan kontrak endpoint autentikasi yang digunakan frontend,
termasuk login, pemeriksaan sesi, refresh token, logout, cookie, CORS, penanganan
error, dan pola `fetch` yang direkomendasikan.

## 1. Informasi umum

- Base URL lokal: `http://127.0.0.1:8000`
- Base path API: `/api/v1`
- Base path autentikasi: `/api/v1/auth`
- Format request login: `application/json`
- Mekanisme autentikasi: cookie `HttpOnly`
- Dokumentasi interaktif: `/docs`
- ReDoc: `/redoc`

Contoh konfigurasi frontend:

```js
const API_URL = "http://127.0.0.1:8000";
const API_V1 = `${API_URL}/api/v1`;
const AUTH_API = `${API_V1}/auth`;
```

> Gunakan host yang konsisten selama development. Jika frontend dibuka melalui
> `http://localhost:5173`, sebaiknya API juga dipanggil melalui `localhost`, bukan
> mencampurkan `localhost` dan `127.0.0.1`. Kebijakan `SameSite` browser ditentukan
> berdasarkan site, bukan hanya konfigurasi CORS.

## 2. Cara kerja autentikasi

Backend tidak mengirim access token atau refresh token di response JSON. Keduanya
disimpan sebagai cookie `HttpOnly`, sehingga tidak dapat dan tidak perlu dibaca
dengan JavaScript.

| Cookie | Fungsi | Path | Masa berlaku default |
| --- | --- | --- | --- |
| `access_token` | Mengautentikasi request API | `/api/v1` | 15 menit |
| `refresh_token` | Memperbarui access token | `/api/v1/auth` | 7 hari |

Karakteristik cookie saat ini:

- `HttpOnly`: token tidak dapat dibaca melalui `document.cookie`.
- `SameSite=Lax`: sesuai untuk deployment same-site.
- `Secure`: mengikuti nilai environment `AUTH_COOKIE_SECURE`.
- Access token dan refresh token menggunakan secret JWT yang berbeda.
- Refresh token dirotasi setiap kali endpoint refresh berhasil.
- Refresh token hanya disimpan dalam bentuk hash di database.

Karena autentikasi menggunakan cookie, setiap request frontend harus menggunakan:

```js
credentials: "include"
```

Jangan mengirim `Authorization: Bearer ...`. Header tersebut bukan bagian dari
kontrak autentikasi backend saat ini.

## 3. Header wajib

### Request `GET`

Request `GET` cukup mengirim cookie melalui `credentials: "include"`.

### Request mutasi

Semua request `POST`, `PUT`, `PATCH`, dan `DELETE` ke `/api/v1` harus berasal dari
origin yang diizinkan dan menyertakan header berikut:

```http
X-Requested-With: XMLHttpRequest
```

Jika request memiliki body JSON, sertakan juga:

```http
Content-Type: application/json
```

Browser mengisi header `Origin` secara otomatis. Frontend tidak perlu dan umumnya
tidak diizinkan mengaturnya secara manual.

Request mutasi tanpa origin yang diizinkan atau tanpa `X-Requested-With` akan
menghasilkan `403 Forbidden`:

```json
{
  "detail": "Origin atau header request tidak diizinkan."
}
```

## 4. Model pengguna

Endpoint login dan session mengembalikan model pengguna berikut:

| Field | Tipe | Keterangan |
| --- | --- | --- |
| `id` | `integer` | ID pengguna |
| `nama` | `string` | Nama pengguna |
| `email` | `string` | Email pengguna |
| `role` | `string` | `ADMIN` atau `ACCOUNTANT` |
| `status` | `boolean` | Status aktif pengguna |

Contoh:

```json
{
  "id": 1,
  "nama": "Admin SIA",
  "email": "admin@example.com",
  "role": "ADMIN",
  "status": true
}
```

## 5. Ringkasan endpoint

| Method | Endpoint | Autentikasi | Status sukses |
| --- | --- | --- | --- |
| `POST` | `/api/v1/auth/login` | Tidak | `200 OK` |
| `GET` | `/api/v1/auth/session` | Access cookie | `200 OK` |
| `POST` | `/api/v1/auth/refresh` | Refresh cookie | `204 No Content` |
| `POST` | `/api/v1/auth/logout` | Cookie jika tersedia | `204 No Content` |

## 6. Login

### `POST /api/v1/auth/login`

Memvalidasi email dan password, membuat sesi baru, lalu memasang access cookie dan
refresh cookie.

Request body:

| Field | Tipe | Wajib | Aturan |
| --- | --- | --- | --- |
| `email` | `string` | Ya | Format email valid, maksimal 150 karakter |
| `password` | `string` | Ya | Panjang 1-128 karakter |

Field tambahan ditolak dengan `422 Unprocessable Entity`. Email di-trim dan
dinormalisasi menjadi huruf kecil.

Contoh request:

```js
const response = await fetch(`${AUTH_API}/login`, {
  method: "POST",
  credentials: "include",
  headers: {
    "Content-Type": "application/json",
    "X-Requested-With": "XMLHttpRequest"
  },
  body: JSON.stringify({
    email: "admin@example.com",
    password: "Correct-password-1"
  })
});
```

Response sukses `200 OK` berisi model pengguna. Token tidak terdapat di body;
browser menerima token melalui header `Set-Cookie`.

```json
{
  "id": 1,
  "nama": "Admin SIA",
  "email": "admin@example.com",
  "role": "ADMIN",
  "status": true
}
```

Kemungkinan response error:

| Status | Kondisi |
| --- | --- |
| `401` | Email, password, atau status pengguna tidak valid |
| `403` | Origin atau header `X-Requested-With` tidak diizinkan |
| `422` | Format body tidak valid |
| `429` | Terlalu banyak percobaan login |

Response `401` sengaja menggunakan pesan yang sama untuk email tidak ditemukan,
password salah, dan pengguna nonaktif:

```json
{
  "detail": "Email atau password tidak valid."
}
```

Response `429`:

```json
{
  "detail": "Terlalu banyak percobaan login. Coba lagi nanti."
}
```

Response tersebut memiliki header `Retry-After` berisi jumlah detik sebelum
frontend sebaiknya mencoba kembali.

```js
if (response.status === 429) {
  const retryAfter = Number(response.headers.get("Retry-After") ?? 0);
  console.log(`Coba kembali dalam ${retryAfter} detik`);
}
```

## 7. Memeriksa sesi aktif

### `GET /api/v1/auth/session`

Mengambil pengguna yang sedang login. Endpoint ini digunakan saat aplikasi pertama
kali dimuat, setelah reload halaman, atau sebelum membuka halaman terproteksi.

```js
const response = await fetch(`${AUTH_API}/session`, {
  method: "GET",
  credentials: "include"
});
```

Response sukses `200 OK` berisi model pengguna.

Response `401 Unauthorized` berarti access cookie tidak tersedia, kedaluwarsa,
tidak valid, sesi telah dicabut, sesi telah berakhir, atau pengguna sudah tidak
aktif.

```json
{
  "detail": "Sesi autentikasi tidak valid."
}
```

Access token yang kedaluwarsa belum selalu berarti refresh session telah berakhir.
Frontend boleh memanggil endpoint refresh satu kali, lalu mengulangi request
session.

## 8. Refresh sesi

### `POST /api/v1/auth/refresh`

Membuat access token baru dan merotasi refresh token. Refresh cookie lama tidak
dapat digunakan lagi setelah rotasi berhasil.

Endpoint ini tidak membutuhkan request body.

```js
const response = await fetch(`${AUTH_API}/refresh`, {
  method: "POST",
  credentials: "include",
  headers: {
    "X-Requested-With": "XMLHttpRequest"
  }
});
```

Response sukses adalah `204 No Content`. Jangan memanggil `response.json()` pada
response ini. Access cookie dan refresh cookie baru dipasang melalui `Set-Cookie`.

Kemungkinan response error:

| Status | Kondisi |
| --- | --- |
| `401` | Refresh cookie tidak ada, kedaluwarsa, tidak valid, sudah pernah dipakai, sesi dicabut, atau pengguna nonaktif |
| `403` | Origin atau header `X-Requested-With` tidak diizinkan |

Jika refresh token lama dipakai kembali setelah rotasi, backend menganggapnya
sebagai replay dan mencabut sesi tersebut. Frontend harus menghapus state pengguna
dan mengarahkan pengguna ke halaman login.

## 9. Logout

### `POST /api/v1/auth/logout`

Mencabut sesi pada database jika sesi dapat dikenali, kemudian menghapus access
cookie dan refresh cookie dari browser.

Endpoint ini tidak membutuhkan request body.

```js
const response = await fetch(`${AUTH_API}/logout`, {
  method: "POST",
  credentials: "include",
  headers: {
    "X-Requested-With": "XMLHttpRequest"
  }
});
```

Response sukses adalah `204 No Content`. Logout bersifat idempotent: pemanggilan
ulang tetap menghasilkan `204` meskipun sesi sudah dicabut atau cookie tidak lagi
valid.

Setelah logout, frontend tetap harus menghapus state pengguna lokal dan berpindah
ke halaman login.

```js
await fetch(`${AUTH_API}/logout`, {
  method: "POST",
  credentials: "include",
  headers: { "X-Requested-With": "XMLHttpRequest" }
});

setCurrentUser(null);
navigate("/login");
```

## 10. Format error

Error autentikasi dan aturan bisnis menggunakan string pada field `detail`:

```json
{
  "detail": "Sesi autentikasi tidak valid."
}
```

Error validasi request menggunakan array:

```json
{
  "detail": [
    {
      "type": "value_error",
      "loc": ["body", "email"],
      "msg": "value is not a valid email address"
    }
  ]
}
```

Input password sengaja dihapus dari detail error validasi agar password tidak
terpantul pada response.

Helper untuk mengambil pesan error:

```js
function getErrorMessage(data, fallback = "Request gagal") {
  if (typeof data?.detail === "string") return data.detail;

  if (Array.isArray(data?.detail)) {
    return data.detail
      .map((error) => error.msg)
      .filter(Boolean)
      .join(", ") || fallback;
  }

  return fallback;
}
```

## 11. Helper `fetch` dengan automatic refresh

Contoh berikut selalu menyertakan cookie, menambahkan header keamanan untuk request
mutasi, mencoba refresh satu kali ketika menerima `401`, lalu mengulangi request
awal. Login, refresh, dan logout tidak boleh memicu automatic refresh.

```js
const API_URL = "http://127.0.0.1:8000";
const API_V1 = `${API_URL}/api/v1`;
const AUTH_API = `${API_V1}/auth`;
const UNSAFE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

function buildHeaders(method, body, headers = {}) {
  const result = new Headers(headers);

  if (UNSAFE_METHODS.has(method)) {
    result.set("X-Requested-With", "XMLHttpRequest");
  }

  if (body !== undefined && !(body instanceof FormData)) {
    result.set("Content-Type", "application/json");
  }

  return result;
}

async function rawApiFetch(path, options = {}) {
  const method = (options.method ?? "GET").toUpperCase();
  const body = options.body;

  return fetch(`${API_V1}${path}`, {
    ...options,
    method,
    credentials: "include",
    headers: buildHeaders(method, body, options.headers)
  });
}

async function apiFetch(path, options = {}) {
  let response = await rawApiFetch(path, options);
  const canRefresh = ![
    "/auth/login",
    "/auth/refresh",
    "/auth/logout"
  ].includes(path);

  if (response.status === 401 && canRefresh) {
    const refreshResponse = await rawApiFetch("/auth/refresh", {
      method: "POST"
    });

    if (refreshResponse.ok) {
      response = await rawApiFetch(path, options);
    }
  }

  if (response.status === 204) return null;

  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const error = new Error(getErrorMessage(data));
    error.status = response.status;
    error.data = data;
    throw error;
  }

  return data;
}
```

Contoh pemakaian:

```js
const currentUser = await apiFetch("/auth/session");
const accounts = await apiFetch("/coa?page=1&page_size=10");
```

### Mencegah refresh paralel

Jika beberapa request menerima `401` secara bersamaan, jangan mengirim beberapa
request refresh secara paralel. Refresh token dirotasi setiap kali digunakan;
request refresh kedua yang masih memakai token lama dapat dianggap replay.

Gunakan satu promise refresh bersama:

```js
let refreshPromise = null;

function refreshSessionOnce() {
  if (!refreshPromise) {
    refreshPromise = rawApiFetch("/auth/refresh", { method: "POST" })
      .finally(() => {
        refreshPromise = null;
      });
  }

  return refreshPromise;
}
```

Gunakan `refreshSessionOnce()` sebagai pengganti pemanggilan langsung
`rawApiFetch("/auth/refresh")` pada helper aplikasi produksi.

## 12. Alur autentikasi frontend

### Saat aplikasi dimuat

1. Panggil `GET /api/v1/auth/session`.
2. Jika `200`, simpan profil pengguna di state aplikasi.
3. Jika `401`, panggil refresh satu kali.
4. Jika refresh berhasil, ulangi request session.
5. Jika refresh gagal, anggap pengguna belum login.

### Saat login

1. Kirim email dan password ke endpoint login.
2. Jika `200`, simpan profil pengguna dari response.
3. Jangan menyimpan token di `localStorage` atau `sessionStorage`.
4. Arahkan pengguna ke halaman sesuai kebutuhan aplikasi.

### Saat request terproteksi menerima `401`

1. Jalankan satu request refresh bersama.
2. Jika refresh berhasil, ulangi request awal satu kali.
3. Jangan melakukan retry tanpa batas.
4. Jika refresh gagal, hapus state pengguna dan arahkan ke login.

### Saat menerima `403`

`403` memiliki dua kemungkinan utama:

- Request mutasi tidak memiliki origin/header yang diizinkan.
- Role pengguna tidak diizinkan mengakses endpoint.

Frontend tidak seharusnya mencoba refresh berulang untuk response `403`.

## 13. Authorization berdasarkan role

Role yang tersedia:

| Role | Keterangan |
| --- | --- |
| `ADMIN` | Administrator aplikasi |
| `ACCOUNTANT` | Pengguna bagian akuntansi |

Endpoint COA saat ini dapat diakses oleh `ADMIN` dan `ACCOUNTANT`. Jika pengguna
sudah terautentikasi tetapi role-nya tidak termasuk role yang diizinkan, response
adalah `403 Forbidden`:

```json
{
  "detail": "Peran pengguna tidak diizinkan."
}
```

Penyembunyian menu berdasarkan role di frontend hanya untuk pengalaman pengguna.
Keputusan izin yang sebenarnya tetap dilakukan backend.

## 14. CORS dan deployment

Origin frontend harus tercantum pada environment `CORS_ORIGINS`. Nilai default
proyek mencakup:

- `http://127.0.0.1:5173`
- `http://localhost:5173`
- `https://sia-azure.vercel.app`

Untuk frontend dan API yang benar-benar cross-site, konfigurasi cookie saat ini
perlu disesuaikan menjadi `SameSite=None` dan `Secure=true`. `Secure=true`
mengharuskan API berjalan melalui HTTPS. Tanpa penyesuaian tersebut, browser dapat
menolak atau tidak mengirim cookie meskipun konfigurasi CORS sudah benar.

Konfigurasi produksi minimum yang perlu dipastikan:

- Frontend menggunakan HTTPS.
- API menggunakan HTTPS.
- `AUTH_COOKIE_SECURE=true`.
- Origin frontend tercantum tepat di `CORS_ORIGINS` tanpa wildcard.
- Strategi `SameSite` cocok dengan hubungan domain frontend dan API.
- `fetch` selalu menggunakan `credentials: "include"`.

## 15. Catatan keamanan frontend

- Jangan menyimpan JWT pada `localStorage`, `sessionStorage`, Redux persistence,
  atau state lain yang dipersistenkan.
- Jangan mencoba membaca cookie token karena cookie bersifat `HttpOnly`.
- Jangan mencatat password atau request body login ke console/log monitoring.
- Jangan menjadikan pemeriksaan role frontend sebagai satu-satunya otorisasi.
- Batasi automatic refresh menjadi satu kali untuk setiap request.
- Setelah refresh gagal, hentikan retry dan arahkan pengguna ke login.
- Tangani `204 No Content` tanpa memanggil `response.json()`.

## 16. Seed pengguna admin

Backend menyediakan seed idempotent untuk membuat satu pengguna administrator
awal. Jalankan migrasi database terlebih dahulu, kemudian jalankan dari direktori
root backend:

```powershell
.\.venv\Scripts\python.exe -m app.database.seed_admin
```

Kredensial default development:

| Field | Nilai default | Environment |
| --- | --- | --- |
| Nama | `Administrator` | `SEED_ADMIN_NAME` |
| Email | `admin@example.com` | `SEED_ADMIN_EMAIL` |
| Password | `Admin123!` | `SEED_ADMIN_PASSWORD` |

Seed memiliki perilaku berikut:

- Email dinormalisasi menjadi huruf kecil.
- Password disimpan sebagai password hash, bukan teks biasa.
- Pengguna dibuat dengan role `ADMIN` dan `status=true`.
- Menjalankan seed berulang kali tidak membuat duplikasi dan tidak mereset
  password admin yang sudah ada.
- Seed gagal jika email yang sama sudah dipakai oleh pengguna non-admin.

Untuk production, ubah seluruh nilai seed terutama password sebelum menjalankan
perintah:

```env
SEED_ADMIN_NAME=Administrator
SEED_ADMIN_EMAIL=admin@domain-aplikasi.example
SEED_ADMIN_PASSWORD=ganti-dengan-password-kuat-dan-unik
```

Setelah admin berhasil dibuat, nilai `SEED_ADMIN_PASSWORD` sebaiknya dihapus dari
environment deployment atau diganti dengan secret yang tidak lagi digunakan.
Jangan menggunakan password default development pada server yang dapat diakses
publik.
