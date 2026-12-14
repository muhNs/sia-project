# Dokumentasi API Saldo Awal

Saldo awal disimpan sebagai satu jurnal `OPENING`. Hanya pengguna dengan role
`ACCOUNTANT` yang dapat mengakses endpoint ini. Semua request mutasi memakai cookie
sesi, `Origin` yang diizinkan, dan header `X-Requested-With: XMLHttpRequest`.

Base path: `/api/v1/opening-balance`.

## Endpoint

| Method | Endpoint | Hasil sukses |
| --- | --- | --- |
| `GET` | `/api/v1/opening-balance` | Jurnal pembuka atau JSON `null` |
| `POST` | `/api/v1/opening-balance` | Membuat satu draft, `201 Created` |
| `PUT` | `/api/v1/opening-balance/{journal_id}` | Mengganti lengkap draft |
| `POST` | `/api/v1/opening-balance/{journal_id}/post` | Memposting draft |

## Request create dan update

```json
{
  "openingDate": "2026-11-01",
  "description": "Saldo awal penggunaan sistem",
  "lines": [
    {"accountCode": "1101", "debit": "1000000.00", "credit": "0.00"},
    {"accountCode": "3101", "debit": "0.00", "credit": "1000000.00"}
  ]
}
```

Aturan utama:

- Minimal dua dan maksimal 200 baris.
- Nominal wajib berupa string desimal nonnegatif, maksimal 17 digit bulat dan dua desimal.
- Tepat satu sisi per baris harus positif.
- Total debit dan kredit harus sama serta lebih besar dari nol.
- Satu akun hanya boleh muncul sekali.
- Akun harus tersedia, `ACTIVE`, dan berkategori `ASSET`, `LIABILITY`, atau `EQUITY`.
- Hanya satu jurnal `OPENING` dapat dibuat. Request create berikutnya menghasilkan `409`.
- Draft dapat diedit. Jurnal `POSTED` hanya dapat dibaca dan posting ulang bersifat idempotent.

## Response

```json
{
  "journalId": 42,
  "transactionCode": "OPEN-20261124-00001",
  "type": "OPENING",
  "status": "DRAFT",
  "openingDate": "2026-11-01",
  "description": "Saldo awal penggunaan sistem",
  "totalDebit": "1000000.00",
  "totalCredit": "1000000.00",
  "lines": [
    {
      "lineNo": 1,
      "accountCode": "1101",
      "accountName": "Kas",
      "debit": "1000000.00",
      "credit": "0.00"
    },
    {
      "lineNo": 2,
      "accountCode": "3101",
      "accountName": "Modal Pemilik",
      "debit": "0.00",
      "credit": "1000000.00"
    }
  ]
}
```

Kode akun dan nominal selalu dikembalikan sebagai string. Total dihitung ulang oleh backend.

## Integrasi frontend

- Gunakan prefix `/api/v1` dan kirim nominal sebagai string, bukan `number`.
- Gunakan `accountCode` dari opsi CoA; jangan kirim ID akun dummy.
- Saat halaman dibuka, gunakan `GET` untuk menentukan mode create, edit draft, atau baca hasil posting.
- Setelah `409` pada create, muat ulang `GET` karena request lain mungkin sudah membuat jurnal.
- Jurnal bertipe `OPENING` pada daftar Jurnal Umum harus diposting melalui endpoint Saldo Awal.
