// Run with: node scripts/verify-accounting-ui.cjs
const assert = require('node:assert/strict')
const fs = require('node:fs')
const vm = require('node:vm')
const axios = require('axios')
const ts = require('typescript')

function load(path, dependencies = {}) {
  const source = fs.readFileSync(path, 'utf8')
  const js = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2023, esModuleInterop: true },
  }).outputText
  const run = vm.runInThisContext(`(function(require, exports) {${js}\n})`, { filename: path })
  const exports = {}
  run(id => {
    if (Object.hasOwn(dependencies, id)) return dependencies[id]
    throw new Error(`Unexpected dependency: ${id}`)
  }, exports)
  return exports
}

const money = load('src/shared/money.ts')
const csvUtils = load('src/shared/csv.ts')
const calculations = load('src/features/reports/api/reportCalculations.ts', { '@/shared/money': money })
const presentation = load('src/features/reports/reportPresentation.ts', {
  '@/features/ledger/ledger.format': load('src/features/ledger/ledger.format.ts'),
  '@/shared/money': money,
})
const { reportCsv } = load('src/features/reports/reportExport.ts', {
  '@/shared/csv': csvUtils,
  './reportPresentation': presentation,
})

function verifyOpeningBalances() {
  const opening = load('src/features/opening-balances/openingBalanceFixture.ts')
  const rows = opening.exampleOpeningRows()
  assert.equal(opening.summarizeOpening(rows).totalDebit, 36000000)
  assert.equal(opening.summarizeOpening(rows).isBalanced, true)
  rows[0].debit = '0'
  assert.equal(opening.summarizeOpening(rows).isBalanced, false)
  assert.equal(opening.summarizeOpening(rows.map(row => ({ ...row, debit: '', credit: '' }))).isBalanced, false)
  for (const value of ['-1', 'NaN', 'Infinity', '1,000', '1e6', '1.123']) {
    assert.equal(opening.validOpeningAmount(value), false)
  }
  assert.equal(opening.validOpeningAmount('123.45'), true)
}

async function verifyReports() {
  const period = { dateFrom: '2026-11-01', dateTo: '2026-11-30' }
  const asOf = period.dateTo
  const entity = 'PT "Contoh", Tbk'
  const branch = { id: 1, code: 'TEST', name: entity }
  const row = (accountCode, accountName, reportGroup, amount) => ({ accountCode, accountName, reportGroup, amount })
  const group = (category, reportGroup, amount) => ({ category, reportGroup, amount })
  const profitLoss = {
    entity, branch, currency: 'IDR', journalCount: 1, ...period,
    mappingIncomplete: true, unmappedAccountCount: 3,
    subtotals: [
      group('REVENUE', 'PENJUALAN', '0.00'),
      group('EXPENSE', 'HPP', '-60000.00'),
      group('EXPENSE', 'BEBAN_OPERASIONAL', '0.00'),
      group('REVENUE', 'BELUM_DIPETAKAN', '500.00'),
      group('EXPENSE', 'BELUM_DIPETAKAN', '300.00'),
    ],
    revenue: [
      row('0012', 'Jasa, "A"', 'PENJUALAN', '100000.00'),
      row('0013', 'Koreksi Penjualan', 'PENJUALAN', '-100000.00'),
      row('0014', 'Akun Nol', 'PENJUALAN', '0.00'),
      row('0015', 'Grup Tersembunyi', 'PENGHASILAN_LAIN', '10.00'),
      row('0016', 'Pendapatan Belum Dipetakan', 'BELUM_DIPETAKAN', '500.00'),
    ],
    expenses: [
      row(null, 'Saldo Akun Nonaktif', 'HPP', '-60000.00'),
      row(null, 'Saldo Akun Nonaktif', 'BELUM_DIPETAKAN', '300.00'),
    ],
    totalRevenue: '500.00', totalExpenses: '-59700.00', grossProfit: null,
    operatingProfit: null, profitBeforeTax: null, profit: '60200.00',
  }
  const balanceSheet = {
    entity, branch, currency: 'IDR', journalCount: 2, asOf,
    subtotals: [
      group('ASSET', 'ASET_LANCAR', '90071992547409.91'),
      group('EQUITY', 'MODAL', '60000.00'),
      group('EQUITY', 'SALDO_LABA', '0.00'),
    ],
    assets: [row('0012', 'Kas', 'ASET_LANCAR', '90071992547409.91')],
    liabilities: [],
    equity: [row(null, 'Saldo Akun Nonaktif', 'MODAL', '60000.00'), row('3109', 'Modal Tersembunyi', 'EKUITAS_LAIN', '30.00')],
    totalAssets: '90071992547409.91', totalLiabilities: '0.00', recordedEquity: '60000.00',
    unclosedEarnings: '-15000.25', totalEquity: '44999.75',
    liabilitiesAndEquity: '44999.75', difference: '90071992502410.16', isBalanced: false,
  }
  const calls = []
  let respond = config => ({ data: config.url === '/reports/profit-loss' ? profitLoss : balanceSheet })
  const adapter = async config => {
    calls.push(config)
    const { data, status = 200 } = respond(config)
    const response = { data, status, statusText: String(status), headers: {}, config }
    if (status >= 400) throw new axios.AxiosError('Request failed', 'ERR_BAD_RESPONSE', config, undefined, response)
    return response
  }
  const http = load('src/lib/http.ts', {
    '@/lib/env': { env: { apiBaseUrl: 'http://localhost:8000/api/v1' } },
    axios: { ...axios, create: config => axios.create({ ...config, adapter }) },
  })
  const reports = load('src/features/reports/api/report.api.ts', {
    '@/lib/http': http,
    '@/shared/config': { USE_MOCK_API: false },
    '@/shared/mock/store': { readStore: () => assert.fail('Live reports must read the backend') },
    '@/shared/money': money,
    './reportCalculations': calculations,
  })

  const signal = new AbortController().signal
  const income = await reports.getProfitLoss(period.dateFrom, period.dateTo, signal)
  const balance = await reports.getBalanceSheet(asOf, signal, 1)
  assert.deepEqual(calls.map(({ method, url, params, withCredentials }) => ({ method, url, params, withCredentials })), [
    { method: 'get', url: '/reports/profit-loss', params: { ...period, branchId: undefined }, withCredentials: true },
    { method: 'get', url: '/reports/balance-sheet', params: { asOf, branchId: 1 }, withCredentials: true },
  ])
  assert.ok(calls.every(call => call.signal === signal))
  assert.equal(income.grossProfitMinor, null)
  assert.equal(income.operatingProfitMinor, null)
  assert.equal(income.revenue[0].code, '0012')
  assert.equal(income.expenses[0].code, null)
  assert.equal(balance.currency, 'IDR')
  assert.equal(balance.totalAssetsMinor, 9007199254740991n)
  assert.equal(balance.unclosedEarningsMinor, -1500025n)
  assert.equal(balance.isBalanced, false)
  assert.equal(balance.subtotals[0].amountMinor, balance.totalAssetsMinor)

  const incomeDoc = presentation.profitLossDocument(income)
  assert.deepEqual(incomeDoc.sections.filter(section => section.title).map(section => section.key), [
    'REVENUE:PENJUALAN', 'EXPENSE:HPP', 'EXPENSE:BEBAN_OPERASIONAL',
    'REVENUE:BELUM_DIPETAKAN', 'EXPENSE:BELUM_DIPETAKAN',
  ])
  assert.deepEqual(incomeDoc.sections[0].rows.map(item => item.code), ['0012', '0013'])
  assert.equal(incomeDoc.sections[0].totals[0].amountMinor, 0n)
  assert.equal(incomeDoc.sections.find(section => section.key === 'EXPENSE:BEBAN_OPERASIONAL').rows.length, 0)
  assert.deepEqual(incomeDoc.sections.slice(-2).map(section => section.rows.map(item => item.code)), [['0016'], [null]])
  const incomeCsv = reportCsv(incomeDoc)
  assert.ok(incomeCsv.startsWith('\uFEFF"PT ""Contoh"", Tbk"'))
  assert.ok(incomeCsv.includes(`"'0012","Jasa, ""A""","100000.00"`))
  assert.ok(incomeCsv.includes('"","Saldo Akun Nonaktif","-60000.00"'))
  assert.ok(incomeCsv.includes('"Laba Kotor","",""'))
  assert.ok(incomeCsv.includes('"Total Penjualan","0.00","0%"'))
  assert.ok(incomeCsv.includes('"Total HPP","-60000.00","−12.000%"'))
  assert.ok(incomeCsv.includes('"Laba / Rugi Bersih","60200.00","12.040%"'))
  assert.ok(incomeCsv.includes('Pemetaan belum lengkap (3 akun).'))
  assert.doesNotMatch(incomeCsv, /Akun Nol|Grup Tersembunyi|Subtotal Penghasilan lain|Laba Operasional|Laba Sebelum Pajak|"Total Beban"/)
  const balanceCsv = reportCsv(presentation.balanceSheetDocument(balance))
  assert.ok(balanceCsv.includes('"Total Aset","90071992547409.91"'))
  assert.ok(balanceCsv.includes('"Total Liabilitas","0.00"'))
  assert.ok(balanceCsv.includes('"","Saldo Akun Nonaktif","60000.00"'))
  assert.ok(balanceCsv.includes('"Subtotal Saldo laba","0.00"'))
  assert.ok(balanceCsv.includes('"Laba / Rugi Belum Ditutup","-15000.25"'))
  assert.ok(balanceCsv.includes('"Total Ekuitas","44999.75"'))
  assert.ok(balanceCsv.includes('"Status Neraca","Belum seimbang"'))
  assert.doesNotMatch(balanceCsv, /Modal Tersembunyi|Subtotal Ekuitas lain|Subtotal Liabilitas/)
  assert.equal(presentation.reportRupiah(balance.totalAssetsMinor), 'Rp 90.071.992.547.409,91')

  await assert.rejects(reports.getProfitLoss(asOf, period.dateFrom), /Tanggal mulai/)
  await assert.rejects(reports.getBalanceSheet('2026-02-30'), /Tanggal laporan tidak valid/)
  assert.equal(calls.length, 2)

  const noGroups = {
    ...profitLoss, subtotals: [], expenses: [], mappingIncomplete: false, unmappedAccountCount: 0,
    totalRevenue: '0.00', totalExpenses: '0.00', operatingProfit: '0.00', profitBeforeTax: '0.00', profit: '0.00',
  }
  respond = () => ({ data: noGroups })
  const totalsOnlyCsv = reportCsv(presentation.profitLossDocument(await reports.getProfitLoss(period.dateFrom, asOf)))
  assert.doesNotMatch(totalsOnlyCsv, /Subtotal|0012|"Pendapatan"|"Beban"/)
  assert.ok(totalsOnlyCsv.includes('"Laba Kotor","",""'))
  assert.ok(totalsOnlyCsv.includes('"Laba / Rugi Bersih","0.00",""'))

  const simple = {
    ...profitLoss, mappingIncomplete: false, unmappedAccountCount: 0,
    subtotals: [group('REVENUE', 'PENJUALAN', '2000000.00'), group('EXPENSE', 'BEBAN_OPERASIONAL', '700000.00')],
    revenue: [row('4101', 'Penjualan', 'PENJUALAN', '2000000.00')],
    expenses: [
      row('6101', 'Beban Gaji', 'BEBAN_OPERASIONAL', '500000.00'),
      row('6102', 'Beban Listrik', 'BEBAN_OPERASIONAL', '200000.00'),
    ],
    totalRevenue: '2000000.00', totalExpenses: '700000.00', grossProfit: '2000000.00',
    operatingProfit: '1300000.00', profitBeforeTax: '1300000.00', profit: '1300000.00',
  }
  respond = () => ({ data: simple })
  const simpleReport = await reports.getProfitLoss(period.dateFrom, asOf)
  const simpleCsv = reportCsv(presentation.profitLossDocument(simpleReport))
  const expectedTotals = [
    '"Total Pendapatan","2000000.00","100%"', '"Laba Kotor","2000000.00","100%"',
    '"Total Beban Operasional","700000.00","35%"', '"Laba / Rugi Bersih","1300000.00","65%"',
  ]
  const indexes = expectedTotals.map(value => simpleCsv.indexOf(value))
  assert.ok(indexes.every((index, position) => index > (indexes[position - 1] ?? -1)))
  assert.equal(simpleCsv.match(/"Total Pendapatan"/g).length, 1)
  assert.doesNotMatch(simpleCsv, /HPP|Laba Operasional|Laba Sebelum Pajak|"Total Beban"/)
  assert.doesNotMatch(reportCsv(presentation.profitLossDocument(simpleReport, false)), /%/)
  assert.equal(presentation.reportPercentage(9007199254740991n, 18014398509481982n), '50%')
  assert.equal(presentation.reportPercentage(100n, -300n), '−33,3%')
  assert.equal(presentation.reportPercentage(100n, 0n), null)

  const empty = { ...noGroups, journalCount: 0, revenue: [], operatingProfit: null, profitBeforeTax: null }
  respond = () => ({ data: empty })
  const emptyReport = await reports.getProfitLoss(period.dateFrom, period.dateTo)
  assert.equal(emptyReport.journalCount, 0)
  assert.deepEqual(emptyReport.revenue, [])
  assert.equal(emptyReport.profitMinor, 0n)

  for (const [status, detail, message] of [
    [403, 'Peran tidak memiliki izin.', 'Peran tidak memiliki izin.'],
    [409, 'Kode akun tidak ditemukan.', 'Kode akun tidak ditemukan.'],
    [422, [{ msg: 'Tanggal tidak valid.' }], 'Tanggal tidak valid.'],
  ]) {
    respond = () => ({ status, data: { detail } })
    await assert.rejects(reports.getBalanceSheet(asOf), { message })
  }

  let refreshed = false
  respond = config => {
    if (config.url === '/auth/refresh') {
      refreshed = true
      return { status: 204 }
    }
    return refreshed ? { data: balanceSheet } : { status: 401 }
  }
  assert.equal((await reports.getBalanceSheet(asOf)).entity, entity)
  assert.deepEqual(calls.slice(-3).map(call => call.url), ['/reports/balance-sheet', '/auth/refresh', '/reports/balance-sheet'])

  respond = () => ({ status: 401 })
  await assert.rejects(reports.getBalanceSheet(asOf), error => error.response.status === 401)
  assert.deepEqual(calls.slice(-2).map(call => call.url), ['/reports/balance-sheet', '/auth/refresh'])
}

function verifyMockReports() {
  const day = '2026-11-01'
  const journal = {
    transactionDate: day, status: 'POSTED',
    lines: [
      { accountId: 1, debitMinor: 6000, creditMinor: 0 },
      { accountId: 2, debitMinor: 0, creditMinor: 6000 },
      { accountId: 3, debitMinor: 1000, creditMinor: 1000 },
    ],
  }
  const source = {
    accounts: [
      { id: 1, code: '0012', name: 'Kas', group: 'ASSET' },
      { id: 2, code: '4101', name: 'Penjualan Lama', group: 'REVENUE', status: 'INACTIVE' },
      { id: 3, code: '4102', name: 'Penjualan Nol', group: 'REVENUE', status: 'ACTIVE' },
    ],
    journals: [journal],
  }
  const income = calculations.calculateProfitLoss(source, day, day, 'Demo')
  const balance = calculations.calculateBalanceSheet(source, day, 'Demo')
  assert.equal(income.profitMinor, 6000)
  assert.deepEqual(income.revenue, [{ code: null, name: 'Saldo Akun Nonaktif', amountMinor: 6000 }])
  assert.doesNotMatch(reportCsv(presentation.profitLossDocument(income)), /Penjualan Lama|Penjualan Nol/)
  assert.equal(balance.unclosedEarningsMinor, 6000)
  assert.equal(balance.isBalanced, true)
}

async function verify() {
  verifyOpeningBalances()
  await verifyReports()
  verifyMockReports()
  console.log('PASS: opening balances, report endpoints, session refresh, response mapping, errors, CSV and mock reports.')
}

verify().catch(error => {
  console.error(error)
  process.exitCode = 1
})
