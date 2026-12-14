# Integrasi Frontend untuk Impor CoA dan Ekspor Buku Besar

Gunakan endpoint berikut dari frontend yang sudah memiliki sesi login. Impor CoA mengirim file dan menerima jumlah akun yang dibuat atau dilewati. Ekspor Buku Besar menerima akun serta periode yang sedang dipilih, lalu mengembalikan seluruh entri sebagai JSON. Jika pengguna mengunduh CSV, frontend membuatnya dari JSON tersebut.

| Kebutuhan | Method dan path | Hasil |
| --- | --- | --- |
| Impor CoA | `POST /api/v1/coa/import` | JSON `{ "created": number, "skipped": number }` |
| Ekspor Buku Besar | `GET /api/v1/ledger/export` | JSON `{ account, period, summary, entries }` |

Kedua endpoint menerima pengguna dengan peran `ADMIN` atau `ACCOUNTANT`. Autentikasi menggunakan cookie sesi `HttpOnly`, sehingga setiap `fetch` harus memakai `credentials: "include"`. Browser mengirim header `Origin` secara otomatis; origin frontend harus termasuk dalam konfigurasi CORS backend. Untuk impor (`POST`), kirim `X-Requested-With: XMLHttpRequest`.

Contoh di bawah memakai URL lokal. Ganti `API_V1` sesuai alamat backend pada lingkungan frontend.

```js
const API_V1 = "http://127.0.0.1:8000/api/v1";

async function readJsonResponse(response) {
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const error = new Error(
      typeof data?.detail === "string"
        ? data.detail
        : `Request gagal (HTTP ${response.status}).`
    );
    error.status = response.status;
    error.detail = data?.detail;
    throw error;
  }
  return data;
}
```

Jika aplikasi sudah memakai `apiFetch` dari [API_AUTH.md](./API_AUTH.md), fungsi itu sudah mengatur cookie dan header untuk `FormData`. Contoh `fetch` langsung di sini dapat dipakai saat belum ada helper tersebut. Tangani `401` dengan alur pembaruan sesi yang dijelaskan dalam dokumentasi autentikasi.

## Impor CoA

### Format file dan respons

Kirim `multipart/form-data` dengan **satu field bernama `file`**. File yang diterima adalah `.csv` UTF-8 (dengan atau tanpa BOM) atau `.xlsx`. Baris terisi pertama menjadi header; baris kosong dilewati. Ketiga kolom berikut wajib ada, tetapi urutannya bebas.

| Kolom | Header yang diterima | Isi |
| --- | --- | --- |
| Kategori | `TYPE`, `Kategori Akun`, `Tipe Akun` | Label kategori pada tabel berikut |
| Kode | `KODE`, `Kode Akun` | Kode akun, 1–20 karakter |
| Nama | `AKUN`, `Nama Akun` | Nama akun, 1–100 karakter |

Kapitalisasi dan spasi di tepi header serta label kategori diabaikan. CSV dapat memakai pemisah koma atau titik koma. Kode teks seperti `0011` tetap memiliki nol awal; sel angka bulat Excel seperti `1101` menjadi kode `"1101"`.

| Label kategori dalam file | Nilai kategori akun | Saldo normal akun baru |
| --- | --- | --- |
| `Aset` | `ASSET` | `DEBIT` |
| `Liabilitas` | `LIABILITY` | `CREDIT` |
| `Ekuitas` | `EQUITY` | `CREDIT` |
| `Income`, `Pendapatan` | `REVENUE` | `CREDIT` |
| `Cost`, `Beban`, `Biaya` | `EXPENSE` | `DEBIT` |

Akun Ekuitas bernama **Prive** memakai saldo normal `DEBIT`. Akun baru berstatus `ACTIVE`. Akun tersimpan dilewati hanya jika kode, nama, kategori, dan saldo normal sama; status serta atribut lain pada akun tersebut tidak berubah.

- `201 Created`: setidaknya satu akun baru disimpan, misalnya `{ "created": 80, "skipped": 0 }`.
- `200 OK`: seluruh akun sudah identik, misalnya `{ "created": 0, "skipped": 80 }`.
- `422`: file, header, atau data tidak valid; termasuk kode berulang dalam file.
- `409`: kode sudah tersimpan dengan nama, kategori, atau saldo normal berbeda.
- `401`: sesi login tidak valid; `403`: peran, origin, atau header request ditolak.

Seluruh batch dibatalkan bila ada kesalahan. Respons `422` dan `409` memakai `detail` berisi daftar masalah. `row` adalah nomor baris fisik mulai dari 1, termasuk ketika CSV memiliki baris baru di dalam teks berkutip. Masalah file secara keseluruhan memakai `row: null` dan `field: "file"`.

```json
{
  "detail": [
    { "row": 4, "field": "TYPE", "message": "Kategori akun tidak dikenali." }
  ]
}
```

### Contoh fetch unggah file

```js
async function importCoa(file) {
  const form = new FormData();
  form.append("file", file);

  const response = await fetch(`${API_V1}/coa/import`, {
    method: "POST",
    credentials: "include",
    headers: { "X-Requested-With": "XMLHttpRequest" },
    body: form
  });

  const result = await readJsonResponse(response);
  return { status: response.status, created: result.created, skipped: result.skipped };
}

function importErrorMessages(error) {
  if (!Array.isArray(error.detail)) return [error.message];
  return error.detail.map((problem) => {
    if (!("field" in problem) || !("message" in problem)) {
      return problem.msg ?? error.message;
    }
    const location = problem.row == null ? "File" : `Baris ${problem.row}`;
    return `${location}, ${problem.field}: ${problem.message}`;
  });
}

// Contoh pemakaian pada event <input type="file" accept=".csv,.xlsx">.
async function handleCoaFileChange(event) {
  const file = event.target.files?.[0];
  if (!file) return;
  try {
    const result = await importCoa(file);
    console.log(`${result.created} dibuat, ${result.skipped} dilewati.`);
    // Muat ulang daftar akun setelah respons sukses.
  } catch (error) {
    console.error(importErrorMessages(error));
    // Tampilkan setiap pesan pada UI. Jika status 401, jalankan alur login/refresh.
  }
}
```

Biarkan browser membuat header `Content-Type` multipart beserta boundary. Mengisinya secara manual tanpa boundary membuat unggahan tidak terbaca.

## Ekspor Buku Besar

### Parameter dan isi JSON

Gunakan akun serta tanggal yang sedang diterapkan di layar. Ketiga parameter berikut wajib dikirim sebagai query string.

| Parameter | Contoh | Aturan |
| --- | --- | --- |
| `account_code` | `0011` | Kode akun, 1–20 karakter; pertahankan nol awal |
| `date_from` | `2026-11-01` | Tanggal awal `YYYY-MM-DD`, inklusif |
| `date_to` | `2026-11-30` | Tanggal akhir `YYYY-MM-DD`, inklusif dan tidak sebelum `date_from` |

`page` dan `page_size` dapat diterima serta divalidasi, tetapi tidak membatasi hasil ekspor. Frontend tidak perlu mengirim keduanya. Filter Buku Besar yang tersedia saat ini adalah akun dan rentang tanggal.

Respons `200 OK` memakai JSON dengan nama field **camelCase**. Nilai nominal adalah **string dua angka desimal**; pakai nilainya langsung untuk tampilan dan CSV agar presisi perhitungan backend terjaga.

```json
{
  "account": {
    "code": "0011",
    "name": "Kas",
    "normalBalance": "DEBIT",
    "status": "ACTIVE"
  },
  "period": { "dateFrom": "2026-11-01", "dateTo": "2026-11-30" },
  "summary": {
    "openingBalance": "1000.00",
    "openingBalanceSide": "DEBIT",
    "totalDebit": "200.00",
    "totalCredit": "50.00",
    "closingBalance": "1150.00",
    "closingBalanceSide": "DEBIT"
  },
  "entries": [
    {
      "id": 101,
      "journalId": 51,
      "journalCode": "JRN-001",
      "journalType": "GENERAL",
      "lineNo": 1,
      "transactionDate": "2026-11-01",
      "description": "Penerimaan kas",
      "debit": "200.00",
      "credit": "0.00",
      "runningBalance": "1200.00",
      "runningBalanceSide": "DEBIT"
    },
    {
      "id": 102,
      "journalId": 52,
      "journalCode": "JRN-002",
      "journalType": "GENERAL",
      "lineNo": 1,
      "transactionDate": "2026-11-30",
      "description": "Pengeluaran kas",
      "debit": "0.00",
      "credit": "50.00",
      "runningBalance": "1150.00",
      "runningBalanceSide": "DEBIT"
    }
  ]
}
```

`entries` memuat semua mutasi akun dalam periode menurut urutan Buku Besar. Hanya jurnal `POSTED` dihitung. Jurnal `OPENING` pada `date_from` masuk saldo awal, sehingga tidak diulang dalam `entries`. Jika periode tidak memiliki mutasi, respons tetap `200` dengan `entries: []` dan `summary` yang terisi. Posisi saldo dapat berubah menjadi `DEBIT`, `CREDIT`, atau `null` saat saldo nol.

### Contoh fetch ekspor

```js
async function fetchLedgerExport({ accountCode, dateFrom, dateTo }) {
  const params = new URLSearchParams({
    account_code: accountCode,
    date_from: dateFrom,
    date_to: dateTo
  });

  const response = await fetch(`${API_V1}/ledger/export?${params}`, {
    credentials: "include"
  });
  return readJsonResponse(response);
}

const ledger = await fetchLedgerExport({
  accountCode: "0011",
  dateFrom: "2026-11-01",
  dateTo: "2026-11-30"
});

console.log(ledger.account.name, ledger.summary.closingBalance);
console.log(ledger.entries.length); // Seluruh entri yang cocok, tanpa paginasi.
```

Untuk respons gagal, `401` berarti sesi tidak valid, `403` berarti peran tidak diizinkan, `404` berarti akun tidak ditemukan, dan `422` berarti parameter tidak valid. Detail validasi `422` mengikuti format validasi FastAPI dengan field `detail` berisi daftar error.

### Membuat unduhan CSV dari JSON

Endpoint ekspor mengirim JSON, bukan file CSV. Contoh berikut membuat CSV di browser, termasuk baris header ketika `entries` kosong. Kolom teks diberi awalan apostrof untuk mempertahankan kode seperti `0011` sebagai teks dan mengurangi risiko formula injection pada spreadsheet. Nominal tetap memakai string dari backend.

```js
function csvCell(value) {
  return `"${String(value ?? "").replaceAll('"', '""')}"`;
}

function csvText(value) {
  const text = String(value ?? "");
  return csvCell(text ? `'${text}` : "");
}

function downloadLedgerCsv(ledger) {
  const columns = [
    "Kode Akun", "Nama Akun", "Tanggal", "Kode Jurnal", "Deskripsi",
    "Debit", "Kredit", "Saldo Berjalan", "Posisi Saldo"
  ];
  const lines = [columns.map(csvCell).join(",")];

  for (const entry of ledger.entries) {
    lines.push([
      csvText(ledger.account.code),
      csvText(ledger.account.name),
      csvText(entry.transactionDate),
      csvText(entry.journalCode),
      csvText(entry.description),
      csvCell(entry.debit),
      csvCell(entry.credit),
      csvCell(entry.runningBalance),
      csvText(entry.runningBalanceSide)
    ].join(","));
  }

  const blob = new Blob(["\uFEFF", lines.join("\r\n")], {
    type: "text/csv;charset=utf-8"
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  const safeCode = ledger.account.code.replace(/[^a-z0-9_-]/gi, "_");
  link.href = url;
  link.download = `ledger-${safeCode}-${ledger.period.dateFrom}-${ledger.period.dateTo}.csv`;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}

// Pakai filter layar saat pengguna menekan tombol Ekspor.
async function handleLedgerExport(activeFilters) {
  const ledger = await fetchLedgerExport(activeFilters);
  downloadLedgerCsv(ledger);
}
```

Rincian endpoint tampilan dan aturan saldo tersedia di [API_LEDGER.md](./API_LEDGER.md). Rincian model akun dan impor tersedia di [API_COA.md](./API_COA.md).
