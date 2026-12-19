import { useCallback } from 'react';
import { useApiRead } from '@/shared/api/useApiRead';
import { getUsers } from '../api/user.api';
import type { UserFilters, UserListResponse } from '../types/user.types';

export function useUsers(filters: UserFilters) {
  const load = useCallback((signal: AbortSignal) => getUsers(filters, signal), [filters]);
  const { data, loading, error, reload } = useApiRead(load);
  const empty: UserListResponse = {
    items: [], total: 0, page: filters.page, pageSize: filters.pageSize, totalPages: 1,
  };
  return { data: data ?? empty, isLoading: loading, error, refetch: reload };
}
