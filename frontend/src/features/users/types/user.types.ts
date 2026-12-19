import type { BranchSummary } from '@/features/branches/types/branch.types';

export type UserRole = 'ADMIN' | 'ACCOUNTANT';
export type UserStatus = 'ACTIVE' | 'INACTIVE';

export interface User {
  id: number;
  name: string;
  email: string;
  role: UserRole;
  status: UserStatus;
  branchId?: number | null;
  branch?: BranchSummary | null;
  createdAt: string;
  updatedAt: string;
}

export interface UserFilters {
  search: string;
  role: 'ALL' | UserRole;
  status: 'ALL' | UserStatus;
  page: number;
  pageSize: number;
  branchId?: number;
}

export interface UserListResponse {
  items: User[];
  total: number;
  page: number;
  pageSize: number;
  totalPages: number;
}

export interface CreateUserPayload {
  name: string;
  email: string;
  password: string;
  role: 'ACCOUNTANT';
  branchId: number;
}

export interface UpdateUserPayload {
  name: string;
  email: string;
  role: UserRole;
  status: UserStatus;
  branchId: number | null;
}

export interface UpdateUserStatusPayload {
  status: UserStatus;
}
