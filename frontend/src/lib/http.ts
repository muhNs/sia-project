import axios, {
  type AxiosError,
  type AxiosRequestConfig,
  type InternalAxiosRequestConfig,
} from 'axios';
import { env } from '@/lib/env';

interface FastApiError {
  detail?: string | { message?: string } | Array<{ msg?: string; message?: string; row?: number; field?: string }>;
  message?: string;
}

interface RetryableRequestConfig extends InternalAxiosRequestConfig {
  _retry?: boolean;
  sessionGeneration?: number;
  sessionIdentity?: number;
}

const API_BASE_URL = env.apiBaseUrl || 'http://127.0.0.1:8000/api/v1';
const UNSAFE_METHODS = new Set(['post', 'put', 'patch', 'delete']);
const AUTH_ENDPOINTS_WITHOUT_REFRESH = ['/auth/login', '/auth/refresh', '/auth/logout'];

const refreshApi = axios.create({
  baseURL: API_BASE_URL,
  timeout: 10_000,
  headers: { Accept: 'application/json' },
  withCredentials: true,
});

let refreshPromise: Promise<void> | null = null;
let sessionGeneration = 0;
let sessionIdentity = 0;

export function invalidatePendingSessionRequests() {
  sessionIdentity += 1;
}
const sessionExpiryListeners = new Set<() => void>();

export function subscribeToSessionExpiry(listener: () => void): () => void {
  sessionExpiryListeners.add(listener);
  return () => { sessionExpiryListeners.delete(listener); };
}

function addMutationHeader(config: InternalAxiosRequestConfig): InternalAxiosRequestConfig {
  if (config.method && UNSAFE_METHODS.has(config.method.toLowerCase())) {
    config.headers.set('X-Requested-With', 'XMLHttpRequest');
  }

  return config;
}

function canRefreshRequest(config?: RetryableRequestConfig): config is RetryableRequestConfig {
  if (!config || config._retry) return false;

  const requestUrl = config.url ?? '';
  return !AUTH_ENDPOINTS_WITHOUT_REFRESH.some((endpoint) => requestUrl.endsWith(endpoint));
}

export function refreshAuthSession(): Promise<void> {
  if (!refreshPromise) {
    refreshPromise = refreshApi
      .post<void>('/auth/refresh', undefined, {
        headers: { 'X-Requested-With': 'XMLHttpRequest' },
      })
      .then(() => { sessionGeneration += 1; })
      .finally(() => {
        refreshPromise = null;
      });
  }

  return refreshPromise;
}

function describeHttpError(error: AxiosError<FastApiError>): string {
  const detail = error.response?.data?.detail;

  if (error.response?.status === 429) {
    const retry = error.response.headers['retry-after'];
    const wait = typeof retry === 'string' && /^\d+$/.test(retry) ? Number(retry) : null;
    const date = typeof retry === 'string' && wait === null ? new Date(retry) : null;
    return wait !== null ? `Terlalu banyak percobaan. Coba lagi dalam ${wait} detik.`
      : date && !Number.isNaN(date.getTime()) ? `Terlalu banyak percobaan. Coba lagi pada ${date.toLocaleString('id-ID')}.`
      : 'Terlalu banyak percobaan. Coba kembali beberapa saat lagi.';
  }

  if (typeof detail === 'string' && detail.trim()) return detail;
  if (detail && typeof detail === 'object' && !Array.isArray(detail) && detail.message) return detail.message;

  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => item?.message ? [item.row && `Baris ${item.row}`, item.field, item.message].filter(Boolean).join(' · ') : item?.msg)
      .filter((message): message is string => typeof message === 'string' && !!message.trim());

    if (messages.length) return messages.join(' · ');
  }

  if (typeof error.response?.data?.message === 'string' && error.response.data.message.trim()) {
    return error.response.data.message;
  }

  if (error.code === 'ECONNABORTED' || error.code === 'ETIMEDOUT') {
    return 'Permintaan melewati batas waktu. Periksa log FastAPI.';
  }

  if (error.code === 'ERR_NETWORK') {
    return 'Gagal terhubung ke backend. Periksa Uvicorn, URL API, dan origin CORS.';
  }

  if (error.response?.status === 401) return 'Sesi Anda berakhir. Silakan masuk kembali.';
  if (error.response?.status === 403) return 'Anda tidak memiliki izin untuk melakukan tindakan ini.';

  return error.response ? `Permintaan gagal (HTTP ${error.response.status}).` : error.message;
}

export const publicApi = axios.create({
  baseURL: API_BASE_URL,
  timeout: 10_000,
  headers: { Accept: 'application/json' },
  withCredentials: true,
});

publicApi.interceptors.request.use((config: RetryableRequestConfig) => {
  if (config._retry && config.sessionIdentity !== sessionIdentity) throw new axios.CanceledError();
  config.sessionGeneration = sessionGeneration;
  config.sessionIdentity = sessionIdentity;
  return addMutationHeader(config);
});

publicApi.interceptors.response.use(
  (response) => response,
  async (error: unknown) => {
    if (!axios.isAxiosError<FastApiError>(error)) {
      return Promise.reject(error);
    }

    // The fetch adapter exposes the error body as a stream for SSE requests.
    if (typeof ReadableStream !== 'undefined' && error.response?.data instanceof ReadableStream) {
      error.response.data = await new Response(error.response.data).json().catch(() => ({}));
    }

    const config = error.config as RetryableRequestConfig | undefined;
    const activeSession = config?.sessionIdentity === sessionIdentity && !config?.signal?.aborted;
    if (error.response?.status === 401 && activeSession && canRefreshRequest(config)) {
      config._retry = true;

      try {
        if (config.sessionGeneration === sessionGeneration) await refreshAuthSession();
        if (config.sessionIdentity === sessionIdentity && !config.signal?.aborted) return publicApi(config as AxiosRequestConfig);
      } catch {
        // Reject the original 401 so callers receive a consistent session error.
      }
    }

    if (error.response?.status === 401 && config?.sessionIdentity === sessionIdentity && !config?.signal?.aborted
      && !AUTH_ENDPOINTS_WITHOUT_REFRESH.some(endpoint => config?.url?.endsWith(endpoint))) {
      invalidatePendingSessionRequests();
      sessionExpiryListeners.forEach(listener => listener());
    }
    error.message = describeHttpError(error);
    return Promise.reject(error);
  },
);

export function getApiErrorMessage(error: unknown, fallbackMessage: string): string {
  if (axios.isCancel(error)) return 'Permintaan dibatalkan.';
  if (axios.isAxiosError(error)) {
    return error.message || fallbackMessage;
  }

  return error instanceof Error && error.message ? error.message : fallbackMessage;
}
