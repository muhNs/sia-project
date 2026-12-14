# Dokumentasi API Buku Besar (Ledger)

Dokumentasi ini menjelaskan endpoint Buku Besar per akun. Ledger hanya membaca
jurnal yang sudah berstatus `POSTED` dan menampilkan saldo awal, mutasi periode,
saldo berjalan, serta saldo akhir.

## 1. Informasi umum

- Base URL lokal: `http://127.0.0.1:8000`
- Base path: `/api/v1`
- Endpoint: `/api/v1/ledger`
- Endpoint ekspor: `/api/v1/ledger/export`
- Format: `application/json`
- Dokumentasi interaktif: `/docs`
- Role yang diizinkan: `ADMIN` dan `ACCOUNTANT`

Autentikasi menggunakan cookie sesi `HttpOnly`. Frontend harus menggunakan
`credentials: "include"`. Request browser juga harus berasal dari origin yang
diizinkan oleh backend.

## 2. Endpoint

### `GET /api/v1/ledger/export`

Menerima `account_code`, `date_from`, `date_to`, serta `page` dan `page_size` opsional dengan validasi yang sama seperti tampilan. `page` dan `page_size` diabaikan saat ekspor: seluruh mutasi yang cocok dikembalikan. Respons adalah JSON, sesuai pola ekspor Jurnal, dengan objek `account`, `period`, `summary`, dan seluruh `entries` yang memakai nama field camelCase seperti contoh di bawah. `pagination` hanya ada pada endpoint tampilan. Periode tanpa mutasi mengembalikan `entries: []` dan tetap memiliki ringkasan saldo.

Jurnal `DRAFT` tidak termasuk. Tanggal batas inklusif dan jurnal `OPENING` pada `date_from` masuk saldo awal. Autentikasi dan izin sama dengan endpoint tampilan: cookie sesi dan peran `ADMIN` atau `ACCOUNTANT`. Error akun tidak ditemukan `404`; parameter tidak valid `422`.

### `GET /api/v1/ledger`

Mengambil buku besar untuk satu akun pada satu periode kalender.

| Parameter | Tipe | Wajib | Default | Aturan |
| --- | --- | --- | --- | --- |
| `account_code` | `string` | Ya | - | Kode akun CoA, maksimal 20 karakter; nol di depan dipertahankan |
| `date_from` | `date` | Ya | - | Format `YYYY-MM-DD` |
| `date_to` | `date` | Ya | - | Format `YYYY-MM-DD`, harus >= `date_from` |
| `page` | `integer` | Tidak | `1` | Minimal `1` |
| `page_size` | `integer` | Tidak | `25` | Rentang `1-100` |

Contoh request:

```http
GET /api/v1/ledger?account_code=1101&date_from=2026-11-01&date_to=2026-11-02&page=2&page_size=1
```

Contoh JavaScript:

```js
const params = new URLSearchParams({
  account_code: "1101",
  date_from: "2026-11-01",
  date_to: "2026-11-02",
  page: "1",
  page_size: "25"
});

const response = await fetch(`${API_URL}/api/v1/ledger?${params}`, {
  credentials: "include"
});
const ledger = await response.json();
```

## 3. Aturan perhitungan

### Sumber data

Data diambil dari `accounts`, `journals`, dan `journal_details`. Hanya detail
jurnal dengan `journals.status = POSTED` dan `journal_details.kode_akun` yang
sama dengan `account_code` yang dihitung.

### Saldo awal periode

Saldo awal adalah akumulasi neto `debit - kredit` dari baris berikut:

- jurnal dengan tanggal sebelum `date_from`; dan
- jurnal `OPENING` yang tanggalnya sama dengan `date_from`.

Jurnal `OPENING` pada `date_from` tidak muncul lagi sebagai mutasi periode.

### Mutasi periode

Mutasi mencakup tanggal `date_from` sampai `date_to` secara inklusif, kecuali
jurnal `OPENING` pada tanggal `date_from` karena sudah dimasukkan ke saldo awal.

Urutan mutasi selalu:

1. tanggal transaksi naik;
2. jurnal `OPENING` lebih dahulu pada tanggal yang sama;
3. `journal.id` naik;
4. `line_no` naik.

Urutan tersebut juga digunakan untuk menghitung saldo berjalan dan paginasi.

### Saldo normal

Nilai saldo response mengikuti saldo normal akun:

| Saldo normal | Nilai saldo API |
| --- | --- |
| `DEBIT` | `total debit - total kredit` |
| `CREDIT` | `-(total debit - total kredit)` |

Nilai positif berarti saldo berada pada sisi normal. Nilai negatif berarti saldo
berada pada sisi berlawanan. Jika nilainya nol, field sisi saldo bernilai `null`.

`totalDebit` dan `totalCredit` hanya menjumlahkan mutasi dalam periode, bukan
saldo awal.

## 4. Response sukses

Status: `200 OK`.

```json
{
  "account": {
    "code": "1101",
    "name": "Kas",
    "normalBalance": "DEBIT",
    "status": "ACTIVE"
  },
  "period": {
    "dateFrom": "2026-11-01",
    "dateTo": "2026-11-02"
  },
  "summary": {
    "openingBalance": "1000000.00",
    "openingBalanceSide": "DEBIT",
    "totalDebit": "200000.00",
    "totalCredit": "50000.00",
    "closingBalance": "1150000.00",
    "closingBalanceSide": "DEBIT"
  },
  "entries": [
    {
      "id": 92,
      "journalId": 52,
      "journalCode": "TRX-20261124-OUT-00001",
      "journalType": "GENERAL",
      "lineNo": 2,
      "transactionDate": "2026-11-02",
      "description": "Bayar beban operasional",
      "debit": "0.00",
      "credit": "50000.00",
      "runningBalance": "1150000.00",
      "runningBalanceSide": "DEBIT"
    }
  ],
  "pagination": {
    "page": 2,
    "pageSize": 1,
    "totalItems": 2,
    "totalPages": 2
  }
}
```

Semua nominal (`openingBalance`, `totalDebit`, `totalCredit`, `closingBalance`,
`debit`, `credit`, dan `runningBalance`) dikembalikan sebagai string dengan dua
angka pecahan. Frontend tidak boleh melakukan perhitungan akuntansi utama dengan
floating point JavaScript.

## 5. Kondisi tanpa mutasi

Akun yang valid tetap menghasilkan `200 OK` walaupun periode tidak memiliki
mutasi. `entries` kosong, `totalItems` bernilai `0`, dan `totalPages` bernilai
`0`; ringkasan tetap berisi saldo awal dan saldo akhir.

Halaman di luar batas juga mengembalikan `entries: []`, tetapi `summary` dan
metadata pagination tetap lengkap.

## 6. Format error

| Status | Kondisi |
| --- | --- |
| `401 Unauthorized` | Cookie sesi tidak ada, kedaluwarsa, atau tidak valid |
| `403 Forbidden` | Role bukan `ADMIN` atau `ACCOUNTANT`, atau request browser tidak diizinkan |
| `404 Not Found` | `account_code` tidak ditemukan |
| `422 Unprocessable Content` | Parameter wajib hilang, tanggal tidak valid, rentang tanggal terbalik, atau page tidak valid |

Contoh akun tidak ditemukan:

```json
{
  "detail": "Akun tidak ditemukan."
}
```

## 7. Integrasi dengan frontend

- Gunakan `account_code`, bukan ID dummy akun.
- Ambil opsi akun dari endpoint CoA yang tersedia; akun `INACTIVE` tetap dapat
  ditampilkan jika memiliki histori Ledger.
- Reset halaman ke `1` ketika akun atau tanggal berubah.
- Abaikan response request filter lama jika request filter baru sudah dikirim.
- Tampilkan `debit`, `credit`, dan `runningBalance` dari backend.
- Gunakan `journalId` dan `journalCode` untuk tautan ke detail jurnal yang boleh
  diakses pengguna.

## 8. Rekonsiliasi

Saldo akhir Ledger harus sama dengan akumulasi neto seluruh detail `POSTED` akun
tersebut sampai `date_to`, menggunakan aturan tanggal dan jurnal `OPENING` yang
sama. Laporan Neraca dan laporan lain harus menggunakan kriteria `POSTED` yang
konsisten dengan endpoint ini.
