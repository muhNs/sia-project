# SIA Accounting Frontend

Frontend aplikasi Sistem Informasi Akuntansi berbasis React, TypeScript, Vite,
dan Tailwind CSS.

## Prasyarat

Pastikan perangkat sudah memiliki:

- Node.js 20.19 atau versi yang lebih baru.
- npm yang terpasang bersama Node.js.
- Backend SIA yang sudah dikonfigurasi dan dapat dijalankan.

Semua perintah berikut dijalankan dari folder `frontend`.

## Get started

### 1. Install dependency

Gunakan `npm install` untuk memasang dependency berdasarkan `package-lock.json`.

#### Command Prompt (CMD), PowerShell, atau Git Bash

```text
npm install
```

### 2. Buat dan atur file environment

Frontend menggunakan file `.env` untuk menentukan mode data dan alamat backend.
Buat file `.env` di folder `frontend`, lalu isi dengan konfigurasi berikut:

```env
VITE_USE_MOCK_API=false
VITE_COA_USE_BACKEND=true
VITE_API_BASE_URL=http://localhost:8000/api/v1
VITE_ENTITY_NAME=SIA
```

Keterangan singkat:

- `VITE_USE_MOCK_API=false` menggunakan data dari backend.
- `VITE_COA_USE_BACKEND=true` mengaktifkan koneksi COA ke backend.
- `VITE_API_BASE_URL` adalah alamat dasar backend beserta prefix API.
- `VITE_ENTITY_NAME` adalah nama entitas yang ditampilkan pada aplikasi.

Jika backend menggunakan host atau port berbeda, sesuaikan nilai
`VITE_API_BASE_URL`. Jalankan ulang server frontend setelah mengubah `.env`.

### 3. Hubungkan ke backend

Pastikan backend sudah berjalan sebelum frontend digunakan. Dari folder
`backend`, jalankan server sesuai dokumentasi backend. Secara default, frontend
menggunakan alamat:

```text
http://localhost:8000/api/v1
```

Pastikan alamat tersebut sama dengan nilai `VITE_API_BASE_URL` di `.env`.

### 4. Jalankan frontend

Jalankan server pengembangan:

```text
npm run dev
```

Buka alamat yang ditampilkan Vite pada terminal, biasanya:

```text
http://localhost:5173
```

Hentikan server dengan `Ctrl+C`.

## Validasi sebelum digunakan

Periksa kualitas kode dengan ESLint:

```text
npm run lint
```

Buat build produksi untuk memastikan TypeScript dan bundling berhasil:

```text
npm run build
```

Untuk melihat hasil build secara lokal:

```text
npm run preview
```
