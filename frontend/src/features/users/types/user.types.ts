export type UserRole = 'ADMIN' | 'ACCOUNTANT';
export type UserStatus = 'ACTIVE' | 'INACTIVE';

export interface User {
  id: number;
  name: string;
  email: string;
  role: UserRole;
  status: UserStatus;
  createdAt: string;
  updatedAt: string;
}

export interface UserFilters {
  search: string;
  role: 'ALL' | UserRole;
  status: 'ALL' | UserStatus;
  page: number;
  pageSize: number;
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
  role: UserRole;
}

export interface UpdateUserPayload {
  name: string;
  email: string;
  role: UserRole;
  status: UserStatus;
}

export interface UpdateUserStatusPayload {
  status: UserStatus;
}
