import { publicApi } from '@/lib/http';
import { USE_MOCK_API } from '../../../shared/config';
import { readStore, transactStore } from '../../../shared/mock/store';
import { requireMockAdmin } from '../../auth/api/auth.api';
import type {
  CreateUserPayload,
  UpdateUserPayload,
  UpdateUserStatusPayload,
  User,
  UserFilters,
  UserListResponse,
} from '../types/user.types';

const USERS_ENDPOINT = '/users';

export async function getUsers(filters: UserFilters, signal?: AbortSignal): Promise<UserListResponse> {
  if (!USE_MOCK_API) {
    const response = await publicApi.get<UserListResponse>(USERS_ENDPOINT, { params: filters, signal });
    return response.data;
  }

  requireMockAdmin();
  const term = filters.search.trim().toLowerCase();
  const data = readStore().users.filter((user) => (
    (!term || `${user.name} ${user.email}`.toLowerCase().includes(term))
    && (!filters.branchId || user.branchId === filters.branchId)
    && (filters.role === 'ALL' || user.role === filters.role)
    && (filters.status === 'ALL' || user.status === filters.status)
  ));
  const totalPages = Math.max(1, Math.ceil(data.length / filters.pageSize));
  const page = Math.min(filters.page, totalPages);
  const start = (page - 1) * filters.pageSize;

  return {
    items: data.slice(start, start + filters.pageSize),
    total: data.length,
    page,
    pageSize: filters.pageSize,
    totalPages,
  };
}

export async function getUser(id: number): Promise<User> {
  if (!USE_MOCK_API) {
    const response = await publicApi.get<User>(`${USERS_ENDPOINT}/${id}`);
    return response.data;
  }

  requireMockAdmin();
  const user = readStore().users.find((item) => item.id === id);
  if (!user) throw new Error('Pengguna tidak ditemukan.');
  return user;
}

export async function createUser(payload: CreateUserPayload): Promise<User> {
  if (!USE_MOCK_API) {
    const response = await publicApi.post<User>(USERS_ENDPOINT, payload);
    return response.data;
  }

  requireMockAdmin();
  return transactStore((database) => {
    const email = payload.email.trim().toLowerCase();
    if (!payload.name.trim() || !email.includes('@')) {
      throw new Error('Nama dan email valid wajib diisi.');
    }
    if (database.users.some((user) => user.email.toLowerCase() === email)) {
      throw new Error('Email sudah digunakan.');
    }

    const now = new Date().toISOString();
    const user: User = {
      id: Math.max(0, ...database.users.map((item) => item.id)) + 1,
      name: payload.name.trim(),
      email,
      role: payload.role,
      branchId: payload.branchId,
      status: 'ACTIVE',
      createdAt: now,
      updatedAt: now,
    };
    database.users.push(user);
    return user;
  });
}

export async function updateUser(id: number, payload: UpdateUserPayload): Promise<User> {
  if (!USE_MOCK_API) {
    const response = await publicApi.put<User>(`${USERS_ENDPOINT}/${id}`, payload);
    return response.data;
  }

  const actor = requireMockAdmin();
  return transactStore((database) => {
    const index = database.users.findIndex((user) => user.id === id);
    if (index < 0) throw new Error('Pengguna tidak ditemukan.');
    if (actor.id === id && (payload.role !== 'ADMIN' || payload.status !== 'ACTIVE')) {
      throw new Error('Admin tidak dapat menonaktifkan atau menurunkan role sesi sendiri.');
    }

    const email = payload.email.trim().toLowerCase();
    if (database.users.some((user) => user.id !== id && user.email.toLowerCase() === email)) {
      throw new Error('Email sudah digunakan.');
    }

    database.users[index] = {
      ...database.users[index],
      name: payload.name.trim(),
      email,
      role: payload.role,
      branchId: payload.branchId,
      status: payload.status,
      updatedAt: new Date().toISOString(),
    };
    return database.users[index];
  });
}

export async function updateUserStatus(
  id: number,
  payload: UpdateUserStatusPayload,
): Promise<User> {
  if (!USE_MOCK_API) {
    const response = await publicApi.patch<User>(`${USERS_ENDPOINT}/${id}/status`, payload);
    return response.data;
  }

  requireMockAdmin();
  const user = readStore().users.find((item) => item.id === id);
  if (!user) throw new Error('Pengguna tidak ditemukan.');
  return updateUser(id, { ...user, branchId: user.branchId ?? null, status: payload.status });
}

export async function resetUserPassword(id: number, payload: { adminPassword: string; newPassword: string; confirmPassword: string }) {
  await publicApi.post<void>(`${USERS_ENDPOINT}/${id}/reset-password`, payload);
}
