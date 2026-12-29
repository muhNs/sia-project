import type { AxiosRequestConfig } from 'axios';
import { publicApi } from '@/lib/http';
import type { ApiAgentError, ApiSnapshot } from './aiAssistant.contract';

export type AgentRunEvent =
  | { type: 'session'; threadId: string }
  | { type: 'progress'; phase: string };

export class AgentStreamError extends Error {
  readonly status: number | undefined;
  readonly data: ApiAgentError;

  constructor(status: number | undefined, data: ApiAgentError) {
    super(typeof data.detail === 'string' ? data.detail : 'Permintaan AI Agen gagal.');
    this.status = status;
    this.data = data;
  }
}

const SSE = 'text/event-stream';

async function readAgentStream(
  body: ReadableStream<Uint8Array>, onEvent: (event: AgentRunEvent) => void,
): Promise<ApiSnapshot> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let pending = '';

  try {
    for (;;) {
      const { value, done } = await reader.read();
      pending += decoder.decode(value, { stream: !done });
      const frames = pending.split(/\r?\n\r?\n/);
      pending = frames.pop() ?? '';
      for (const frame of frames) {
        const lines = frame.split(/\r?\n/);
        const kind = lines.find((line) => line.startsWith('event:'))?.slice(6).trim();
        const payload = lines.filter((line) => line.startsWith('data:'))
          .map((line) => line.slice(5).replace(/^ /, '')).join('\n');
        if (!payload) continue;
        switch (kind) {
          case 'session': {
            const { thread_id } = JSON.parse(payload) as { thread_id: string };
            onEvent({ type: 'session', threadId: thread_id });
            break;
          }
          case 'progress': {
            const { phase } = JSON.parse(payload) as { phase: string };
            onEvent({ type: 'progress', phase });
            break;
          }
          case 'snapshot':
            return JSON.parse(payload) as ApiSnapshot;
          case 'error': {
            const { status, ...error } = JSON.parse(payload) as ApiAgentError & { status: number };
            throw new AgentStreamError(status, error);
          }
        }
      }
      if (done) {
        throw new AgentStreamError(undefined, {
          code: 'stream_interrupted', detail: 'Koneksi SSE berakhir sebelum hasil sesi diterima.',
        });
      }
    }
  } finally {
    await reader.cancel().catch(() => undefined);
    reader.releaseLock();
  }
}

export async function postAgentRun(
  path: string, body: unknown, config: AxiosRequestConfig, onEvent?: (event: AgentRunEvent) => void,
): Promise<ApiSnapshot> {
  // A single run can wait for several sequential provider calls.
  const requestConfig = { ...config, timeout: 0 };
  if (!onEvent || typeof ReadableStream === 'undefined') {
    const { data } = await publicApi.post<ApiSnapshot>(path, body, requestConfig);
    return data;
  }

  const response = await publicApi.post<ReadableStream<Uint8Array>>(path, body, {
    ...requestConfig,
    adapter: 'fetch',
    responseType: 'stream',
    headers: { Accept: 'text/event-stream, application/json' },
  });
  const contentType = String(response.headers['content-type'] ?? '');
  if (contentType.split(';')[0].trim().toLowerCase() !== SSE) {
    return new Response(response.data).json() as Promise<ApiSnapshot>;
  }
  return readAgentStream(response.data, onEvent);
}
