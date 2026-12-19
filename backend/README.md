# SIA Accounting Backend

Backend aplikasi Sistem Informasi Akuntansi berbasis FastAPI, SQLAlchemy,
Alembic, dan MySQL.

## Prasyarat

Pastikan perangkat sudah memiliki:

- Python 3.11 atau versi yang kompatibel.
- MySQL Server yang aktif.
- Database MySQL dan user yang dapat mengaksesnya.

Semua perintah berikut dijalankan dari folder `backend`.

## Get started

### 1. Buat virtual environment dan install dependency

Pilih perintah sesuai terminal yang digunakan.

#### Command Prompt (CMD)

```bat
python -m venv .venv
.venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

#### PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Jika PowerShell menolak aktivasi karena execution policy, jalankan ini sekali
untuk sesi terminal yang sedang aktif, lalu ulangi perintah aktivasi:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

#### Git Bash

```bash
python -m venv .venv
source .venv/Scripts/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Jika berhasil, nama environment seperti `(.venv)` akan muncul pada prompt
terminal.

### 2. Buat dan atur file environment

Salin `.env.example` menjadi `.env`, kemudian isi nilai konfigurasi database.
Jangan mengubah `.env.example` dan jangan membagikan file `.env`.

#### Command Prompt (CMD)

```bat
copy .env.example .env
```

#### PowerShell

```powershell
Copy-Item .env.example .env
```

#### Git Bash

```bash
cp .env.example .env
```

Buka `.env` dan sesuaikan bagian berikut dengan MySQL lokal:

```env
DB_HOST=127.0.0.1
DB_PORT=3306
DB_NAME=sia_db
DB_USER=root
DB_PASSWORD=password_database
DB_ECHO=false
```

`DB_NAME` harus menunjuk ke database yang sudah dibuat, sedangkan `DB_USER`
dan `DB_PASSWORD` harus memiliki izin untuk membuat serta mengubah tabel.

### 3. Hubungkan database dan jalankan migrasi

Pastikan MySQL sedang berjalan, database pada `DB_NAME` sudah tersedia, dan
virtual environment masih aktif. Jalankan migrasi sampai revisi terbaru
(`head`).

#### Command Prompt (CMD)

```bat
.venv\Scripts\activate.bat
python -m alembic -c alembic.ini upgrade head
```

#### PowerShell

```powershell
.\.venv\Scripts\Activate.ps1
python -m alembic -c alembic.ini upgrade head
```

#### Git Bash

```bash
source .venv/Scripts/activate
python -m alembic -c alembic.ini upgrade head
```

Perintah tersebut menjalankan seluruh migrasi yang belum diterapkan, termasuk
migrasi awal. Jika berhasil, struktur tabel database siap digunakan aplikasi.

### Menjalankan seed admin

Setelah migrasi selesai, pastikan nilai berikut sudah diatur di `.env`:

```env
SEED_ADMIN_NAME=Administrator
SEED_ADMIN_EMAIL=admin@gmail.com
SEED_ADMIN_PASSWORD=
```

Untuk bootstrap pertama, isi `SEED_ADMIN_PASSWORD` dengan password kuat sepanjang
15–128 karakter.

Jalankan seed admin dari folder `backend` dengan virtual environment aktif:

```text
python -m app.database.seed_admin
```

Seed membuat satu administrator aktif. Pengulangan dengan email yang sama
mempertahankan akun dan password yang ada. Jika akun admin yang ada memiliki
email berbeda atau nonaktif, seed berhenti dan melaporkan konflik.

## Memperbarui struktur database

Setiap kali model SQLAlchemy berubah, buat migrasi baru dari folder `backend`
dengan virtual environment aktif:

```text
python -m alembic -c alembic.ini revision --autogenerate -m "deskripsi perubahan"
python -m alembic -c alembic.ini upgrade head
```

Periksa file migrasi yang dihasilkan sebelum menjalankan `upgrade head`.
Untuk melihat posisi database saat ini:

```text
python -m alembic -c alembic.ini current
```

## Menjalankan backend

Setelah environment, `.env`, dan migrasi siap, jalankan server pengembangan:

```text
python -m uvicorn app.main:app --reload
```

Hentikan server dengan `Ctrl+C`.
