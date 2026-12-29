import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';
import ts from 'typescript';

const require = createRequire(import.meta.url);
const root = new URL('../', import.meta.url);

// Exercise the actual TypeScript API and shared Axios interceptors with an offline
// HTTP adapter. No test framework or live provider credentials are required.
function loadTypeScript(relativePath, dependencies) {
  const filename = fileURLToPath(new URL(relativePath, root));
  const compiled = ts.transpileModule(readFileSync(filename, 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2023, esModuleInterop: true },
  }).outputText;
  const module = { exports: {} };
  const wrapper = vm.runInThisContext(`(function(require, module, exports) {${compiled}\n})`, { filename });
  wrapper((name) => {
    if (Object.hasOwn(dependencies, name)) return dependencies[name];
    if (name === 'axios') return require(name);
    throw new Error(`Unexpected runtime dependency: ${name}`);
  }, module, module.exports);
  return module.exports;
}

const timestamp = '2026-11-30T02:00:00Z';
function snapshot(overrides = {}) {
  return {
    thread_id: 'thread-123', title: 'Tagihan listrik', status: 'READY_FOR_REVIEW',
    model_key: 'gemini', created_at: timestamp, updated_at: timestamp,
    proposal_version: 3, can_approve: true,
    messages: [{ role: 'user', content: 'Tagihan listrik Rp350.000' }, { role: 'assistant', content: 'Siap ditinjau.' }],
    transactions: [{
      transaction_id: 'tx-stable', sequence: 1, description: 'Tagihan listrik', transaction_date: '2026-11-30', status: 'VALID',
      lines: [
        { account_code: '5001', account_name: 'Beban listrik', debit: '350000.00', credit: '0.00' },
        { account_code: '1001', account_name: null, debit: '0.00', credit: '350000.00' },
      ],
      total_debit: '350000.00', total_credit: '350000.00', questions: [], issues: [], edit_issues: [],
      candidates: {}, facts: {}, llm_origins: [{ model_key: 'gemini', node: 'parse_and_clarify' }],
    }],
    transaction_summary: {
      total: 1, active: 1, cancelled: 0, valid: 1, needs_clarification: 0, needs_correction: 0,
      total_debit: '350000.00', total_credit: '350000.00', ready: true,
    },
    affected_transaction_ids: [], saved_journals: [], domain_question: null, closure_reason: null,
    waiting_for: 'human_review', can_retry: false, model_usage: [], ...overrides,
  };
}

function setup(respond, fetchResponse) {
  const calls = [];
  const http = loadTypeScript('src/lib/http.ts', { '@/lib/env': { env: { apiBaseUrl: 'http://localhost:8000/api/v1' } } });
  if (fetchResponse) {
    http.publicApi.defaults.env = { ...http.publicApi.defaults.env, fetch: fetchResponse };
  }
  http.publicApi.defaults.adapter = async (config) => {
    calls.push(config);
    const data = await respond(config);
    return { data, status: 200, statusText: 'OK', headers: {}, config };
  };
  const api = loadTypeScript('src/features/ai-agent/api/aiAssistant.api.ts', {
    '@/lib/http': http,
    './aiAssistant.stream': loadTypeScript('src/features/ai-agent/api/aiAssistant.stream.ts', { '@/lib/http': http }),
    '@/shared/money': loadTypeScript('src/shared/money.ts', {}),
    '@/shared/config': { USE_MOCK_API: false },
    '@/features/journals/api/journal.api': { createJournalDraftBatch: () => { throw new Error('Live approval must use the agent endpoint'); } },
    '@/features/journals/journal.validation': { localToday: () => '2026-11-30' },
  });
  return { api, calls };
}

function payload(config) {
  return JSON.parse(config.data);
}

test('SSE delivers progress before the final snapshot and handles split UTF-8 frames', async () => {
  const encoder = new TextEncoder();
  let writer;
  let progressReceived;
  const progress = new Promise((resolve) => { progressReceived = resolve; });
  const received = [];
  const { api } = setup(undefined, async (request) => {
    assert.equal(request.url, 'http://localhost:8000/api/v1/ai-agent/threads');
    assert.equal(request.method, 'POST');
    assert.equal(request.credentials, 'include');
    assert.equal(request.headers.get('Accept'), 'text/event-stream, application/json');
    assert.equal(request.headers.get('X-Requested-With'), 'XMLHttpRequest');
    assert.deepEqual(await request.json(), { message: 'Tagihan listrik' });
    return new Response(new ReadableStream({
      start(controller) {
        writer = controller;
        controller.enqueue(encoder.encode(': keep-alive\r\n\r\nevent: session\r\ndata: {"thread_id":"thread-123"}\r\n\r\n'));
        controller.enqueue(encoder.encode('event: progress\ndata: {"phase":"parse_'));
        controller.enqueue(encoder.encode('and_clarify"}\n\n'));
      },
    }), { status: 201, headers: { 'Content-Type': 'text/event-stream; charset=utf-8' } });
  });
  const result = api.createAgentThread({ message: 'Tagihan listrik' }, [], undefined, (event) => {
    received.push(event);
    if (event.type === 'progress') progressReceived();
  });
  await progress;
  assert.deepEqual(received, [
    { type: 'session', threadId: 'thread-123' },
    { type: 'progress', phase: 'parse_and_clarify' },
  ]);
  const final = snapshot({ messages: [{ role: 'assistant', content: 'Draf ? Rp100.000' }] });
  const frame = encoder.encode('event: snapshot\ndata: ' + JSON.stringify(final) + '\n\n');
  const split = frame.indexOf(0xe2) + 1;
  writer.enqueue(frame.slice(0, split));
  writer.enqueue(frame.slice(split));
  writer.close();
  assert.equal((await result).messages[0].content, 'Draf ? Rp100.000');
});

test('SSE reports action errors, interrupted streams and JSON fallbacks without replaying POST', async () => {
  let calls = 0;
  const responses = [
    () => new Response('event: error\ndata: {"status":409,"code":"stale_version","detail":"Versi usulan berubah."}\n\n',
      { headers: { 'Content-Type': 'text/event-stream' } }),
    () => new Response('event: progress\ndata: {"phase":"human_review"}\n\n',
      { headers: { 'Content-Type': 'text/event-stream' } }),
    () => Response.json({ detail: 'Aksi tidak valid.', code: 'invalid_action' }, { status: 422 }),
    () => Response.json(snapshot()),
  ];
  const { api } = setup(undefined, async () => responses[calls++]());
  const action = { action: 'approve', proposalVersion: 3 };
  const send = () => api.actOnAgentThread('thread-123', action, [], undefined, () => {});
  for (const [status, code] of [[409, 'stale_version'], [undefined, 'stream_interrupted'], [422, 'invalid_action']]) {
    await assert.rejects(send, (error) => {
      const context = api.getAgentErrorContext(error);
      assert.equal(context.status, status);
      assert.equal(context.code, code);
      return true;
    });
  }
  assert.equal((await send()).threadId, 'thread-123');
  assert.equal(calls, 4);
});

test('model catalog and paginated history retain server metadata', async () => {
  const { api, calls } = setup((config) => config.url === '/ai-agent/models'
    ? { items: [{ model_key: 'gabungan', label: 'Gemini + GPT', kind: 'combination' }], default_model_key: null }
    : { items: [snapshot()], page: 2, page_size: 10, total: 21 });
  assert.deepEqual(await api.listAgentModels(), {
    items: [{ modelKey: 'gabungan', label: 'Gemini + GPT', kind: 'combination' }], defaultModelKey: null,
  });
  const page = await api.listAgentThreads(undefined, 2, 10);
  assert.equal(page.total, 21);
  assert.equal(page.page, 2);
  assert.equal(page.items[0].modelKey, 'gemini');
  assert.deepEqual(calls[1].params, { page: 2, page_size: 10 });
  assert.equal(calls[0].withCredentials, true);
});

test('creation sends only message/model_key and normalizes real snapshot fields', async () => {
  const { api, calls } = setup(() => snapshot());
  const first = await api.createAgentThread({ message: 'Tagihan listrik', modelKey: 'gemini' }, []);
  const second = await api.getAgentThread('thread-123');
  assert.deepEqual(payload(calls[0]), { message: 'Tagihan listrik', model_key: 'gemini' });
  assert.equal(calls[0].headers.get('X-Requested-With'), 'XMLHttpRequest');
  assert.equal(calls[0].withCredentials, true);
  assert.equal(calls[0].timeout, 0);
  assert.equal(first.transactions[0].status, 'READY_FOR_REVIEW');
  assert.equal(first.transactions[0].sourceStatus, 'VALID');
  assert.equal(first.transactions[0].lines[1].accountName, '1001');
  assert.equal(first.messages[0].id, second.messages[0].id);
  assert.equal(first.transactions[0].lines[0].clientId, second.transactions[0].lines[0].clientId);
  await api.createAgentThread({ message: 'Tanpa pilihan' }, []);
  assert.deepEqual(payload(calls[2]), { message: 'Tanpa pilihan' });
});

test('pending proposals preserve null totals, questions and 1-based validation issues', async () => {
  const raw = snapshot({ status: 'NEEDS_CLARIFICATION', can_approve: false });
  Object.assign(raw.transactions[0], {
    status: 'NEEDS_CLARIFICATION', lines: [], total_debit: null, total_credit: null,
    questions: ['Dibayar dari mana?', 'Bank apa?'],
    edit_issues: [{ transaction_id: 'tx-stable', message: 'Akun tidak aktif', line_index: 2 }],
  });
  const { api } = setup(() => raw);
  const result = await api.getAgentThread('thread-123');
  assert.equal(result.transactions[0].totalDebit, null);
  assert.equal(result.transactions[0].clarification.question, 'Dibayar dari mana?\nBank apa?');
  assert.deepEqual(result.transactions[0].validationErrors, ['Baris 2: Akun tidak aktif']);
});

test('clarification targets stable IDs and domain clarification omits transaction_id', async () => {
  const { api, calls } = setup(() => snapshot());
  await api.actOnAgentThread('thread-123', { action: 'clarify', proposalVersion: 3, transactionId: 'tx-stable', answer: 'Bank BCA' }, []);
  await api.actOnAgentThread('thread-123', { action: 'clarify', proposalVersion: 3, answer: 'Transaksi usaha' }, []);
  assert.deepEqual(payload(calls[0]), { action: 'clarify', proposal_version: 3, transaction_id: 'tx-stable', answer: 'Bank BCA' });
  assert.deepEqual(payload(calls[1]), { action: 'clarify', proposal_version: 3, answer: 'Transaksi usaha' });
});

test('transaction selection sends stable IDs and maps server summary and restored issues', async () => {
  const raw = snapshot();
  const electricity = { ...raw.transactions[0], sequence: 3 };
  const loan = { ...electricity, transaction_id: 'tx-loan', sequence: 1, status: 'CANCELLED' };
  const other = { ...loan, transaction_id: 'tx-other', sequence: 2 };
  const cancelled = snapshot({
    transactions: [electricity, other, loan], affected_transaction_ids: ['tx-loan', 'tx-other'],
    transaction_summary: { ...raw.transaction_summary, total: 3, active: 1, cancelled: 2 },
    proposal_version: 4,
  });
  const restored = snapshot({
    transactions: [electricity, other, { ...loan, status: 'NEEDS_CORRECTION', issues: [{ message: 'Akun dinonaktifkan' }] }],
    transaction_summary: { ...raw.transaction_summary, total: 3, active: 2, cancelled: 1, needs_correction: 1, ready: false },
    affected_transaction_ids: ['tx-loan'], proposal_version: 5, can_approve: false,
  });
  const { api, calls } = setup((config) => payload(config).action === 'cancel_transaction' ? cancelled : restored);
  const first = await api.actOnAgentThread('thread-123', {
    action: 'cancel_transaction', proposalVersion: 3, transactionIds: ['tx-loan', 'tx-other'],
  }, []);
  const second = await api.actOnAgentThread('thread-123', {
    action: 'restore_transaction', proposalVersion: 4, transactionIds: ['tx-loan'],
  }, []);
  assert.equal(calls[0].url, '/ai-agent/threads/thread-123/actions');
  assert.deepEqual(payload(calls[0]), { action: 'cancel_transaction', proposal_version: 3, transaction_ids: ['tx-loan', 'tx-other'] });
  assert.deepEqual(payload(calls[1]), { action: 'restore_transaction', proposal_version: 4, transaction_ids: ['tx-loan'] });
  assert.deepEqual(first.transactions.map(({ sequence, status }) => [sequence, status]), [[1, 'CANCELLED'], [2, 'CANCELLED'], [3, 'READY_FOR_REVIEW']]);
  assert.deepEqual(first.affectedTransactionIds, ['tx-loan', 'tx-other']);
  assert.deepEqual(first.transactionSummary, {
    total: 3, active: 1, cancelled: 2, valid: 1, needsClarification: 0, needsCorrection: 0,
    totalDebit: '350000.00', totalCredit: '350000.00', ready: true,
  });
  assert.equal(second.transactions[0].status, 'NEEDS_CORRECTION');
  assert.deepEqual(second.transactions[0].validationErrors, ['Akun dinonaktifkan']);
  assert.equal(second.canApprove, false);
});

test('saved journals map by transaction ID and cancelled proposals retain their status', async () => {
  const raw = snapshot({ status: 'DRAFT_SAVED', can_approve: false, waiting_for: null });
  const base = raw.transactions[0];
  raw.transactions = [
    { ...base, sequence: 4, transaction_id: 'tx-four' },
    { ...base, sequence: 2, transaction_id: 'tx-two', status: 'CANCELLED' },
    { ...base, sequence: 3, transaction_id: 'tx-three' },
    base,
  ];
  raw.saved_journals = [
    { transaction_id: 'tx-four', journal_id: 44, transaction_code: 'JU-44' },
    { transaction_id: 'tx-stable', journal_id: 11, transaction_code: 'JU-11' },
  ];
  const { api } = setup(() => raw);
  const result = await api.getAgentThread('thread-123');
  assert.deepEqual(result.transactions.map(({ sequence, status }) => [sequence, status]), [
    [1, 'DRAFT_SAVED'], [2, 'CANCELLED'], [3, 'READY_FOR_REVIEW'], [4, 'DRAFT_SAVED'],
  ]);
  assert.deepEqual(result.savedJournals.map(({ transactionId, journalId }) => [transactionId, journalId]), [
    ['tx-four', 44], ['tx-stable', 11],
  ]);
});

test('edit nests changes and excludes response/editor-only fields', async () => {
  const { api, calls } = setup(() => snapshot());
  await api.actOnAgentThread('thread-123', {
    action: 'edit', proposalVersion: 3, transactionId: 'tx-stable',
    transaction: { description: 'Listrik kantor', transactionDate: '2026-11-30', lines: [
      { clientId: 'editor-id', accountCode: '5001', accountName: 'Beban listrik', debit: 350000, credit: '' },
      { clientId: 'other-id', accountCode: '1001', debit: '', credit: 350000 },
    ] },
  }, []);
  assert.deepEqual(payload(calls[0]), {
    action: 'edit', proposal_version: 3, transaction_id: 'tx-stable',
    changes: { description: 'Listrik kantor', transaction_date: '2026-11-30', lines: [
      { accountCode: '5001', debit: '350000.00', credit: '0.00' },
      { accountCode: '1001', debit: '0.00', credit: '350000.00' },
    ] },
  });
});

test('approve/cancel contain only action and version; saved codes come from transaction_code', async () => {
  const { api, calls } = setup(() => snapshot({ status: 'DRAFT_SAVED', can_approve: false,
    saved_journals: [{ transaction_id: 'tx-stable', journal_id: 123, transaction_code: 'JU-123' }],
  }));
  const saved = await api.actOnAgentThread('thread-123', { action: 'approve', proposalVersion: 3, requestId: 'legacy-client-key' }, []);
  await api.actOnAgentThread('thread-123', { action: 'cancel', proposalVersion: 3 }, []);
  assert.deepEqual(payload(calls[0]), { action: 'approve', proposal_version: 3 });
  assert.deepEqual(payload(calls[1]), { action: 'cancel', proposal_version: 3 });
  assert.equal(saved.savedJournals[0].journalCode, 'JU-123');
  assert.equal(saved.transactions[0].status, 'DRAFT_SAVED');
});

test('retry resumes checkpoint using retry=true with no body', async () => {
  const { api, calls } = setup(() => snapshot());
  await api.retryAgentThread('thread-123');
  assert.equal(calls[0].url, '/ai-agent/threads/thread-123/actions');
  assert.deepEqual(calls[0].params, { retry: true });
  assert.equal(calls[0].data, undefined);
  assert.equal(calls[0].headers.get('X-Requested-With'), 'XMLHttpRequest');
});

test('model switch uses PATCH and returns metadata without fabricating a version', async () => {
  const { api, calls } = setup(() => ({ thread_id: 'thread-123', model_key: 'grok', updated_at: timestamp }));
  assert.deepEqual(await api.updateAgentThreadModel('thread-123', 'grok'), {
    threadId: 'thread-123', modelKey: 'grok', updatedAt: timestamp,
  });
  assert.equal(calls[0].method, 'patch');
  assert.deepEqual(payload(calls[0]), { model_key: 'grok' });
  assert.equal(calls[0].headers.get('X-Requested-With'), 'XMLHttpRequest');
});

test('service errors retain recovery context and provider 503 does not trigger auth refresh', async () => {
  const axios = require('axios');
  const { api, calls } = setup((config) => {
    const response = { status: 503, data: { detail: 'Provider sibuk', code: 'provider_busy', thread_id: 'thread-123', snapshot: snapshot({ can_retry: true }) }, config };
    throw new axios.AxiosError('Request failed', 'ERR_BAD_RESPONSE', config, undefined, response);
  });
  await assert.rejects(api.createAgentThread({ message: 'Tagihan listrik' }, []), (error) => {
    const context = api.getAgentErrorContext(error);
    assert.equal(error.message, 'Provider sibuk');
    assert.equal(context.status, 503);
    assert.equal(context.code, 'provider_busy');
    assert.equal(context.threadId, 'thread-123');
    assert.equal(context.snapshot.canRetry, true);
    return true;
  });
  assert.equal(calls.length, 1);
});

test('FastAPI validation detail arrays remain readable and cancellation reaches Axios', async () => {
  const axios = require('axios');
  const { api, calls } = setup((config) => {
    throw new axios.AxiosError('Invalid', 'ERR_BAD_REQUEST', config, undefined, {
      status: 422, data: { detail: [{ msg: 'Minimal satu perubahan' }] }, config,
    });
  });
  await assert.rejects(api.getAgentThread('thread-123'), { message: 'Minimal satu perubahan' });
  const controller = new AbortController();
  controller.abort();
  await assert.rejects(api.getAgentThread('thread-123', controller.signal), (error) => axios.isCancel(error));
  assert.equal(calls.length, 1);
});
