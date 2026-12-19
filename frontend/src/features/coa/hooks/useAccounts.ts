import { useCallback, useEffect, useState } from 'react';
import { getApiErrorMessage } from '../../../lib/http';
import { getAccounts } from '../api/coa.api';
import type { AccountListQuery, PaginatedAccountResult } from '../types/coa.types';

const initialResult: PaginatedAccountResult = {
  items: [],
  total: 0,
  page: 1,
  pageSize: 10,
};

export function useAccounts(
  { search, group, status, page, pageSize, branchId, reportGroup }: AccountListQuery,
  onPageChange: (page: number) => void,
) {
  const [data, setData] = useState<PaginatedAccountResult>(initialResult);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [reloadKey, setReloadKey] = useState(0);

  const refetch = useCallback(() => {
    setReloadKey((current) => current + 1);
  }, []);

  useEffect(() => {
    const controller = new AbortController();

    async function load() {
      setLoading(true);
      setError('');

      try {
        const result = await getAccounts(
          { search, group, status, page, pageSize, branchId, reportGroup },
          controller.signal,
        );
        if (controller.signal.aborted) return;
        const lastPage = Math.max(1, Math.ceil(result.total / pageSize));
        if (page > lastPage) {
          onPageChange(lastPage);
          return;
        }
        setData(result);
      } catch (err) {
        if (controller.signal.aborted) return;
        setError(getApiErrorMessage(err, 'Gagal memuat Chart of Accounts.'));
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }

    void load();
    return () => controller.abort();
  }, [search, group, status, page, pageSize, branchId, reportGroup, reloadKey, onPageChange]);

  return {
    items: data.items,
    total: data.total,
    loading,
    error,
    refetch,
  };
}
