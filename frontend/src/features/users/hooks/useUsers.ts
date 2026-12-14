import { useCallback, useEffect, useState } from 'react';
import { getUsers } from '../api/user.api';
import type { UserFilters, UserListResponse } from '../types/user.types';

const initialResult: UserListResponse = {
  items: [],
  total: 0,
  page: 1,
  pageSize: 10,
  totalPages: 1,
};

export function useUsers(filters: UserFilters) {
  const [data, setData] = useState<UserListResponse>(initialResult);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  const refetch = useCallback(() => setReloadKey((value) => value + 1), []);

  useEffect(() => {
    let active = true;
    queueMicrotask(() => {
      if (!active) return;
      setIsLoading(true);
      setError(null);
      getUsers(filters)
        .then((response) => { if (active) setData(response); })
        .catch((err: unknown) => { if (active) setError(err instanceof Error ? err.message : 'Terjadi kesalahan.'); })
        .finally(() => { if (active) setIsLoading(false); });
    });

    return () => {
      active = false;
    };
  }, [filters, reloadKey]);

  return { data, isLoading, error, refetch };
}
