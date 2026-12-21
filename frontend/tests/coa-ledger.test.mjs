import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';
import ts from 'typescript';

const require = createRequire(import.meta.url);
const axios = require('axios');
const root = new URL('../', import.meta.url);

function loadTypeScript(relativePath, dependencies = {}) {
  const filename = fileURLToPath(new URL(relativePath, root));
  const compiled = ts.transpileModule(readFileSync(filename, 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2023, esModuleInterop: true },
  }).outputText;
  const module = { exports: {} };
  const wrapper = vm.runInThisContext(`(function(require, module, exports) {${compiled}\n})`, { filename });
  wrapper((name) => {
    if (Object.hasOwn(dependencies, name)) return dependencies[name];
    if (name === 'axios') return axios;
    throw new Error(`Unexpected runtime dependency: ${name}`);
  }, module, module.exports);
  return module.exports;
}

const csv = loadTypeScript('src/shared/csv.ts');
const ledgerExport = loadTypeScript('src/features/ledger/ledger.export.ts', { '@/shared/csv': csv });
const validation = loadTypeScript('src/features/ledger/ledger.validation.ts');
const money = loadTypeScript('src/shared/money.ts');
const journalHelpers = loadTypeScript('src/features/journals/journal.helpers.ts', {
  '@/shared/money': money,
  '@/features/ledger/ledger.format': loadTypeScript('src/features/ledger/ledger.format.ts'),
});

function loadJournalApi(dependencies = {}) {
  return loadTypeScript('src/features/journals/api/journal.api.ts', {
    '@/lib/http': {}, '@/shared/csv': csv, '@/shared/config': { USE_MOCK_API: false },
    '@/shared/mock/store': {}, '@/features/auth/api/auth.api': {}, '../journal.validation': {}, '@/shared/api/accounts': {},
    '@/shared/money': money, '../journal.helpers': journalHelpers,
    ...dependencies,
  });
}

function setup(respond) {
  const calls = [];
  const http = loadTypeScript('src/lib/http.ts', { '@/lib/env': { env: { apiBaseUrl: 'http://localhost:8000/api/v1' } } });
  http.publicApi.defaults.adapter = async (config) => {
    calls.push(config);
    const { data, status = 200 } = await respond(config);
    const response = { data, status, statusText: String(status), headers: {}, config };
    if (status >= 400) throw new axios.AxiosError('Request failed', 'ERR_BAD_RESPONSE', config, undefined, response);
    return response;
  };
  const coa = loadTypeScript('src/features/coa/api/coa.api.ts', { '../../../lib/http': http });
  const importer = loadTypeScript('src/features/coa/coa.import.ts', { '@/lib/http': http });
  const ledger = loadTypeScript('src/features/ledger/api/ledger.api.ts', {
    '@/lib/http': http,
    '@/shared/config': { USE_MOCK_API: false },
    '@/shared/mock/store': { readStore: () => { throw new Error('Live export must call the backend'); } },
    '../ledger.validation': validation,
    '@/shared/api/accounts': {},
  });
  return { calls, http, coa, importer, ledger };
}

const filters = { accountCode: '0011', dateFrom: '2026-11-01', dateTo: '2026-11-30', page: 3, pageSize: 1 };
function ledgerFixture(count = 3) {
  return {
    account: { code: '0011', name: 'Kas café Indonesia', normalBalance: 'DEBIT', status: 'ACTIVE' },
    period: { dateFrom: filters.dateFrom, dateTo: filters.dateTo },
    summary: { openingBalance: '1000.00', openingBalanceSide: 'DEBIT', totalDebit: '1.00', totalCredit: '2.00', closingBalance: '-1.00', closingBalanceSide: 'CREDIT' },
    entries: Array.from({ length: count }, (_, index) => ({
      id: index + 1, journalId: index + 10, journalCode: `JRN-${index}`, journalType: 'GENERAL', lineNo: 1,
      transactionDate: index === 0 ? filters.dateFrom : filters.dateTo,
      description: index === 0 ? 'Pembelian "kertas", kantor\r\nJakarta' : ' =HYPERLINK("https://example.com")',
      debit: '9007199254740993.01', credit: '0.00', runningBalance: index === 0 ? '-10.25' : '0.00',
      runningBalanceSide: index === 0 ? 'CREDIT' : null,
    })),
  };
}

// Minimal CSV reader to verify logical rows even when a quoted description has newlines.
function parseCsv(value) {
  const rows = [];
  let row = [], cell = '', quoted = false;
  for (let i = 0; i < value.length; i++) {
    const char = value[i];
    if (char === '"') {
      if (quoted && value[i + 1] === '"') { cell += '"'; i++; }
      else quoted = !quoted;
    } else if (char === ',' && !quoted) { row.push(cell); cell = ''; }
    else if (char === '\r' && value[i + 1] === '\n' && !quoted) {
      row.push(cell); rows.push(row); row = []; cell = ''; i++;
    } else cell += char;
  }
  row.push(cell); rows.push(row);
  return rows;
}

test('CSV and XLSX imports send one file with session/CSRF headers; 201 and 200 preserve counts', async () => {
  let attempt = 0;
  const { coa, calls, http } = setup(() => ++attempt === 1
    ? { status: 201, data: { created: 80, skipped: 0 } }
    : { status: 200, data: { created: 0, skipped: 80 } });
  http.publicApi.defaults.headers.common['Content-Type'] = 'application/json';
  for (const [index, name] of ['CoA.csv', 'CoA.xlsx'].entries()) {
    const file = new File(['TYPE,KODE,AKUN\nAset,0011,Kas'], name);
    assert.deepEqual(await coa.importAccounts(file), index === 0 ? { created: 80, skipped: 0 } : { created: 0, skipped: 80 });
    const request = calls[index];
    assert.equal(request.url, '/coa/import');
    assert.equal(request.method, 'post');
    assert.equal(request.withCredentials, true);
    assert.equal(request.headers.get('X-Requested-With'), 'XMLHttpRequest');
    assert.equal(request.headers.get('Content-Type'), false);
    assert.ok(request.data instanceof FormData);
    assert.deepEqual([...request.data.keys()], ['file']);
    assert.equal(request.data.get('file'), file);
  }
});

test('file validation accepts case-insensitive CSV/XLSX and rejects XLS or missing file', () => {
  const { importer } = setup(() => ({ data: {} }));
  for (const name of ['CoA.CSV', 'CoA.XLSX']) assert.equal(importer.validateAccountImportFile(new File([''], name)), '');
  for (const name of ['CoA.xls', 'CoA.csv.exe', 'CoA']) assert.match(importer.validateAccountImportFile(new File([''], name)), /tidak didukung/);
  assert.match(importer.validateAccountImportFile(null), /Pilih satu file/);
});

test('422 row/file issues and 409 conflicts stay structured for recovery with the selected file', async () => {
  for (const status of [422, 409]) {
    const issues = [
      { row: 4, field: 'TYPE', message: status === 409 ? 'Akun tersimpan berbeda.' : 'Kategori akun tidak dikenali.' },
      { row: null, field: 'file', message: 'Seluruh batch dibatalkan.' },
    ];
    const { coa, importer } = setup(() => ({ status, data: { detail: issues } }));
    await assert.rejects(coa.importAccounts(new File(['invalid'], 'CoA.csv')), (error) => {
      assert.equal(error.response.status, status);
      assert.deepEqual(importer.getAccountImportIssues(error), issues);
      return true;
    });
  }
});

test('import errors support FastAPI validation, generic failures, network and forbidden responses', async () => {
  const { importer } = setup(() => ({ data: {} }));
  const fastApi = new axios.AxiosError('Request failed', '', undefined, undefined, { data: { detail: [{ loc: ['body', 'file'], msg: 'Field required' }] } });
  assert.deepEqual(importer.getAccountImportIssues(fastApi), [{ row: null, field: 'body.file', message: 'Field required' }]);
  assert.equal(importer.getAccountImportIssues(new Error('Jaringan terputus'))[0].message, 'Jaringan terputus');
  const { coa, importer: denied } = setup(() => ({ status: 403, data: { detail: 'Akses ditolak' } }));
  await assert.rejects(coa.importAccounts(new File([''], 'CoA.csv')), (error) => {
    assert.equal(denied.getAccountImportIssues(error)[0].message, 'Akses ditolak');
    return true;
  });
});

test('ledger export sends only applied account/period, preserves all entries and subsequent filters', async () => {
  const raw = ledgerFixture(52);
  const { ledger, calls } = setup(() => ({ data: raw }));
  assert.deepEqual(await ledger.getLedgerExport(filters), raw);
  assert.equal(calls[0].url, '/ledger/export');
  assert.equal(calls[0].withCredentials, true);
  assert.deepEqual(calls[0].params, { branchId: undefined, accountCode: '0011', dateFrom: '2026-11-01', dateTo: '2026-11-30' });
  await ledger.getLedgerExport({ ...filters, branchId: 2, accountCode: '0022', dateFrom: '2026-12-01', dateTo: '2026-12-31', page: 99 });
  assert.deepEqual(calls[1].params, { branchId: 2, accountCode: '0022', dateFrom: '2026-12-01', dateTo: '2026-12-31' });
});

test('ledger CSV preserves ordering, UTF-8 BOM, quotes, multiline text, decimal precision and balance side', () => {
  const fixture = ledgerFixture();
  const output = ledgerExport.ledgerToCsv(fixture);
  assert.equal(output[0], '\uFEFF');
  const rows = parseCsv(output.slice(1));
  assert.deepEqual(rows[0], ['Periode', '2026-11-01', '2026-11-30']);
  assert.deepEqual(rows[6], ['Kode Akun', 'Nama Akun', 'Tanggal', 'Kode Jurnal', 'Deskripsi', 'Debit', 'Kredit', 'Saldo Berjalan', 'Posisi Saldo']);
  assert.equal(rows.length, 10);
  for (const [index, entry] of fixture.entries.entries()) {
    const row = rows[index + 7];
    assert.equal(row[0], "'0011");
    assert.equal(row[1], fixture.account.name);
    assert.equal(row[2], entry.transactionDate);
    assert.equal(row[3], entry.journalCode);
    assert.equal(row[4], index === 0 ? entry.description : `'${entry.description}`);
    assert.equal(row[5], entry.debit);
    assert.equal(row[6], entry.credit);
    assert.equal(row[7], entry.runningBalance);
    assert.equal(row[8], entry.runningBalanceSide ?? '');
  }
  assert.equal(ledgerExport.ledgerCsvFilename(fixture), 'buku-besar_0011_2026-11-01_2026-11-30.csv');
  fixture.account.code = '../0011';
  assert.equal(ledgerExport.ledgerCsvFilename(fixture), 'buku-besar____0011_2026-11-01_2026-11-30.csv');
});

test('text cells neutralize spreadsheet formulas and control/whitespace prefixes', () => {
  for (const text of ['=1+1', '+SUM(A1)', '-1+1', '@SUM(A1)', '\tfoo', '\rfoo', '\nfoo', ' \t=1', '\u0000=1', '＝1']) {
    assert.ok(csv.csvTextCell(text).startsWith('"\''), JSON.stringify(text));
  }
  assert.equal(csv.csvCell('-9007199254740993.01'), '"-9007199254740993.01"');
});

test('shared CSV extraction retains Journal export columns, decimal formatting and escaping', () => {
  const journalApi = loadJournalApi();
  const output = journalApi.journalsToCsv([{
    transactionDate: '2026-11-01', transactionCode: 'JRN-1', description: 'Penerimaan "kas", Jakarta',
    type: 'GENERAL', status: 'POSTED', source: 'MANUAL',
    lines: [{ accountCode: '1101', accountName: '=nama', debit: '9007199254740993.25', credit: 0 }],
  }]);
  assert.equal(output[0], '\uFEFF');
  const rows = parseCsv(output.slice(1));
  assert.deepEqual(rows[0], ['Tanggal', 'Kode Transaksi', 'Deskripsi', 'Jenis', 'Status', 'Sumber', 'Kode Akun', 'Nama Akun', 'Debit', 'Kredit']);
  assert.deepEqual(rows[1], ['2026-11-01', "'JRN-1", 'Penerimaan "kas", Jakarta', 'GENERAL', 'POSTED', 'MANUAL', "'1101", "'=nama", '9007199254740993.25', '0.00']);
});

test('mock journal totals include posted journals across pages, with decimal precision', async () => {
  const journal = (id, transactionDate, status, minor) => ({
    id, transactionDate, status, transactionCode: `JRN-${id}`, description: 'Uji',
    lines: [
      { id: id * 2, accountId: 1, debitMinor: minor, creditMinor: 0 },
      { id: id * 2 + 1, accountId: 2, debitMinor: 0, creditMinor: minor },
    ],
  });
  const journalApi = loadJournalApi({
    '@/shared/config': { USE_MOCK_API: true },
    '@/features/auth/api/auth.api': { requireMockUser: () => ({ id: 1 }) },
    '@/shared/mock/store': { readStore: () => ({
      accounts: [], users: [],
      journals: [
        journal(1, '2026-11-09', 'POSTED', 1025),
        journal(2, '2026-11-10', 'POSTED', 2001),
        journal(3, '2026-11-11', 'DRAFT', 10000),
        journal(4, '2026-12-01', 'POSTED', 3000),
      ],
    }) },
  });
  const query = {
    search: '', accountCode: '', source: '', status: '',
    dateFrom: '2026-11-01', dateTo: '2026-11-30', page: 1, pageSize: 1,
  };
  const first = await journalApi.getJournals(query);
  const second = await journalApi.getJournals({ ...query, page: 2 });
  assert.equal(first.items[0].status, 'DRAFT');
  assert.equal(second.items[0].status, 'POSTED');
  for (const page of [first, second]) {
    assert.equal(page.postedTotalDebit, '30.26');
    assert.equal(page.postedTotalCredit, '30.26');
  }
  const drafts = await journalApi.getJournals({ ...query, status: 'DRAFT' });
  assert.equal(drafts.postedTotalDebit, '0.00');
  assert.equal(drafts.postedTotalCredit, '0.00');
});

test('empty export retains the CSV summary and backend failures propagate', async () => {
  const fixture = ledgerFixture(0);
  const { ledger } = setup(() => ({ data: fixture }));
  assert.equal((await ledger.getLedgerExport(filters)).entries.length, 0);
  assert.equal(parseCsv(ledgerExport.ledgerToCsv(fixture).slice(1)).length, 7);
  const { ledger: denied } = setup(() => ({ status: 404, data: { detail: 'Akun tidak ditemukan.' } }));
  await assert.rejects(denied.getLedgerExport(filters), /Akun tidak ditemukan/);
});

test('invalid or incomplete account/period never calls ledger export endpoint', async () => {
  const { ledger, calls } = setup(() => ({ data: {} }));
  for (const patch of [
    { accountCode: '' }, { dateFrom: '' }, { dateTo: '2026-10-31' },
    { dateFrom: '2026-02-30' }, { dateTo: '2026-13-01' }, { dateFrom: '0000-01-01' },
  ]) await assert.rejects(ledger.getLedgerExport({ ...filters, ...patch }));
  assert.equal(calls.length, 0);
});

test('mock ledger export also returns every entry without repeating opening balances', async () => {
  const account = { id: 1, code: '0011', name: 'Kas', normalBalance: 'DEBIT', status: 'ACTIVE' };
  const journal = (id, transactionDate, type = 'GENERAL') => ({
    id, transactionDate, type, status: 'POSTED', transactionCode: `JRN-${id}`, description: 'Mutasi',
    lines: [{ id, accountId: 1, debitMinor: 100, creditMinor: 0 }],
  });
  const ledger = loadTypeScript('src/features/ledger/api/ledger.api.ts', {
    '@/lib/http': {}, '@/shared/config': { USE_MOCK_API: true }, '../ledger.validation': validation, '@/shared/api/accounts': {},
    '@/shared/mock/store': { readStore: () => ({ accounts: [account], journals: [journal(1, filters.dateFrom, 'OPENING'), journal(2, filters.dateFrom), journal(3, filters.dateTo)] }) },
  });
  const page = await ledger.getLedger({ ...filters, page: 2, pageSize: 1 });
  const exported = await ledger.getLedgerExport({ ...filters, page: 2, pageSize: 1 });
  assert.equal(page.entries.length, 1);
  assert.equal(exported.entries.length, 2);
  assert.deepEqual(exported.entries.map(entry => entry.journalId), [2, 3]);
  assert.equal(exported.summary.openingBalance, '1.00');
  assert.equal(exported.entries.at(-1).runningBalance, '3.00');
});
