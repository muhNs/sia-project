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
const presentation = load('src/features/reports/reportPresentation.ts')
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
  const profitLoss = {
    entity, currency: 'IDR', journalCount: 1, ...period,
    subtotals: [{ category: 'REVENUE', reportGroup: 'PENJUALAN_BERSIH', amount: '0.00' }],
    revenue: [{ accountCode: '0012', accountName: 'Jasa, "A"', reportGroup: 'PENJUALAN_BERSIH', amount: '0.00' }],
    expenses: [],
    totalRevenue: '0.00', totalExpenses: '0.00', grossProfit: '0.00', operatingProfit: null, profit: '0.00',
  }
  const balanceSheet = {
    entity, currency: 'IDR', journalCount: 2, asOf,
    subtotals: [{ category: 'ASSET', reportGroup: 'ASET_LANCAR', amount: '90071992547409.91' }],
    assets: [{ accountCode: '0012', accountName: 'Kas', reportGroup: 'ASET_LANCAR', amount: '90071992547409.91' }],
    liabilities: [],
    equity: [{ accountCode: '3101', accountName: 'Modal', reportGroup: 'MODAL', amount: '60000.00' }],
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
  const balance = await reports.getBalanceSheet(asOf, signal)
  assert.deepEqual(calls.map(({ method, url, params, withCredentials }) => ({ method, url, params, withCredentials })), [
    { method: 'get', url: '/reports/profit-loss', params: period, withCredentials: true },
    { method: 'get', url: '/reports/balance-sheet', params: { asOf }, withCredentials: true },
  ])
  assert.ok(calls.every(call => call.signal === signal))
  assert.equal(income.grossProfitMinor, 0)
  assert.equal(income.operatingProfitMinor, null)
  assert.equal(income.revenue[0].code, '0012')
  assert.equal(balance.currency, 'IDR')
  assert.equal(balance.totalAssetsMinor, Number.MAX_SAFE_INTEGER)
  assert.equal(balance.unclosedEarningsMinor, -1500025)
  assert.equal(balance.isBalanced, false)
  assert.equal(balance.subtotals[0].amountMinor, balance.totalAssetsMinor)

  const incomeCsv = reportCsv(presentation.profitLossDocument(income))
  assert.ok(incomeCsv.startsWith('\uFEFF"PT ""Contoh"", Tbk"'))
  assert.ok(incomeCsv.includes(`"'0012","Jasa, ""A""","0.00"`))
  assert.ok(incomeCsv.includes('"Laba / Rugi Kotor","0.00"'))
  assert.ok(!incomeCsv.includes('Laba / Rugi Operasional'))
  const balanceCsv = reportCsv(presentation.balanceSheetDocument(balance))
  assert.ok(balanceCsv.includes('"Total Aset","90071992547409.91"'))
  assert.ok(balanceCsv.includes('"Laba / Rugi Belum Ditutup","-15000.25"'))
  assert.ok(balanceCsv.includes('"Total Ekuitas","44999.75"'))
  assert.ok(balanceCsv.includes('"Status Neraca","Belum seimbang"'))
  assert.equal(presentation.reportRupiah(balance.totalAssetsMinor), 'Rp 90.071.992.547.409,91')

  await assert.rejects(reports.getProfitLoss(asOf, period.dateFrom), /Tanggal mulai/)
  await assert.rejects(reports.getBalanceSheet('2026-02-30'), /Tanggal laporan tidak valid/)
  assert.equal(calls.length, 2)

  const empty = { ...profitLoss, journalCount: 0, revenue: [], subtotals: [], grossProfit: null }
  respond = () => ({ data: empty })
  const emptyReport = await reports.getProfitLoss(period.dateFrom, period.dateTo)
  assert.equal(emptyReport.journalCount, 0)
  assert.deepEqual(emptyReport.revenue, [])
  assert.equal(emptyReport.profitMinor, 0)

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

async function verify() {
  verifyOpeningBalances()
  await verifyReports()
  console.log('PASS: opening balances, report endpoints, session refresh, response mapping, errors and CSV.')
}

verify().catch(error => {
  console.error(error)
  process.exitCode = 1
})
