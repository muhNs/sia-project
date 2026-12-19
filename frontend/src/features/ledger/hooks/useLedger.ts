import { useCallback, useEffect, useState } from 'react';
import { getLedgerFilterError } from '../ledger.validation';
import { getLedger } from '../api/ledger.api';
import type { LedgerFilters, LedgerResponse } from '../types/ledger.types';

function hasCompleteFilters(filters: LedgerFilters) {
  return !getLedgerFilterError(filters);
}

export function useLedger(filters: LedgerFilters) {
  const [data, setData] = useState<LedgerResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState('');
  const [reloadKey, setReloadKey] = useState(0);

  const refetch = useCallback(() => {
    setReloadKey((current) => current + 1);
  }, []);

  useEffect(() => {
    if (!hasCompleteFilters(filters)) {
      return;
    }

    const controller = new AbortController();

    queueMicrotask(() => {
      if (!controller.signal.aborted) {
        setIsLoading(true);
        setError('');
      }
    });
    getLedger(filters, controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) setData(result);
      })
      .catch((requestError: unknown) => {
        if (!controller.signal.aborted) {
          setData(null);
          setError(requestError instanceof Error ? requestError.message : 'Gagal memuat buku besar.');
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsLoading(false);
      });

    return () => controller.abort();
  }, [filters, reloadKey]);

  const dataMatchesFilters = Boolean(
    data
    && data.account.code === filters.accountCode
    && data.period.dateFrom === filters.dateFrom
    && data.period.dateTo === filters.dateTo
    && (!filters.branchId || data.branch?.id === filters.branchId),
  );

  return {
    data: dataMatchesFilters ? data : null,
    isLoading: hasCompleteFilters(filters) ? isLoading : false,
    error: hasCompleteFilters(filters) ? error : '',
    refetch,
  };
}
