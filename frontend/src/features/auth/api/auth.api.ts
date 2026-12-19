import axios from 'axios';
import { invalidatePendingSessionRequests, publicApi, refreshAuthSession } from '@/lib/http';
import type { User } from '../../users/types/user.types';
import { USE_MOCK_API } from '../../../shared/config';
import { readStore } from '../../../shared/mock/store';

interface AuthUserResponse {
  id: number;
  nama: string;
  email: string;
  role: User['role'];
  status: boolean;
  branchId: User['branchId'];
  branch: User['branch'];
}

const SESSION_KEY = 'script-accounting-session-v1';

function toUser(user: AuthUserResponse): User {
  return {
    id: user.id,
    name: user.nama,
    email: user.email,
    role: user.role,
    status: user.status ? 'ACTIVE' : 'INACTIVE',
    branchId: user.branchId,
    branch: user.branch,
    createdAt: '',
    updatedAt: '',
  };
}

export function requireMockUser(): User {
  const id = Number(localStorage.getItem(SESSION_KEY));
  const user = readStore().users.find(item => item.id === id && item.status === 'ACTIVE');
  if (!user) throw new Error('Silakan login terlebih dahulu.');
  return user;
}
export function requireMockAdmin(): User {
  const user = requireMockUser();
  if (user.role !== 'ADMIN') throw new Error('Akses ini hanya tersedia untuk Admin.');
  return user;
}
export async function getSession(): Promise<User | null> {
  if (!USE_MOCK_API) {
    try {
      const response = await publicApi.get<AuthUserResponse>('/auth/session');
      return toUser(response.data);
    } catch (error) {
      if (axios.isAxiosError(error) && error.response?.status === 401) return null;
      throw error;
    }
  }

  try { return requireMockUser(); } catch { return null; }
}
export async function login(email: string, password: string): Promise<User> {
  if (!USE_MOCK_API) {
    const response = await publicApi.post<AuthUserResponse>('/auth/login', { email, password });
    invalidatePendingSessionRequests();
    return toUser(response.data);
  }

  const user = readStore().users.find(item => item.email.toLowerCase() === email.trim().toLowerCase() && item.status === 'ACTIVE');
  if (!user) throw new Error('Pilih email akun simulasi aktif yang tersedia.');
  // Development identity selection, not password authentication. No password is stored.
  localStorage.setItem(SESSION_KEY, String(user.id));
  return user;
}
export async function logout(): Promise<void> {
  if (!USE_MOCK_API) {
    invalidatePendingSessionRequests();
    await publicApi.post('/auth/logout');
  }
  else localStorage.removeItem(SESSION_KEY);
}

export async function refreshSession(): Promise<void> {
  if (!USE_MOCK_API) await refreshAuthSession();
}
