import axios, {
  type AxiosError,
  type AxiosRequestConfig,
  type InternalAxiosRequestConfig,
} from 'axios';
import { env } from '@/lib/env';

interface FastApiError {
  detail?: string | Array<{ msg?: string }>;
  message?: string;
}

interface RetryableRequestConfig extends InternalAxiosRequestConfig {
  _retry?: boolean;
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
      .then(() => undefined)
      .finally(() => {
        refreshPromise = null;
      });
  }

  return refreshPromise;
}

function describeHttpError(error: AxiosError<FastApiError>): string {
  const detail = error.response?.data?.detail;

  if (typeof detail === 'string' && detail.trim()) {
    return detail;
  }

  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => item?.msg)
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

publicApi.interceptors.request.use(addMutationHeader);

publicApi.interceptors.response.use(
  (response) => response,
  async (error: unknown) => {
    if (!axios.isAxiosError<FastApiError>(error)) {
      return Promise.reject(error);
    }

    const config = error.config;
    if (error.response?.status === 401 && canRefreshRequest(config)) {
      config._retry = true;

      try {
        await refreshAuthSession();
        return publicApi(config as AxiosRequestConfig);
      } catch {
        // Reject the original 401 so callers receive a consistent session error.
      }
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
