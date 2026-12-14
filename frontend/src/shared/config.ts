import { env } from '@/lib/env';

export const USE_MOCK_API = (import.meta.env.VITE_USE_MOCK_API ?? 'true') === 'true';
export const API_BASE_URL = env.apiBaseUrl;
export const ENTITY_NAME = import.meta.env.VITE_ENTITY_NAME ?? ' SIA';