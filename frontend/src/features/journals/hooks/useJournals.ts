import { useCallback, useEffect, useState } from 'react';
import axios from 'axios';
import { getJournals } from '../api/journal.api';
import type { JournalListQuery, PaginatedJournalResult } from '../types/journal.types';

const initialResult: PaginatedJournalResult = {
  items: [],
  total: 0,
  page: 1,
  pageSize: 10,
  draftCount: 0,
  postedCount: 0,
};

export function useJournals(query: JournalListQuery) {
  const [result, setResult] = useState(initialResult);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setResult(await getJournals(query));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Terjadi kesalahan saat memuat jurnal.');
    } finally {
      setLoading(false);
    }
  }, [query]);

  useEffect(() => {
    const controller = new AbortController();
    queueMicrotask(() => {
      if (controller.signal.aborted) return;
      setLoading(true);
      setError(null);
      getJournals(query, controller.signal)
        .then(setResult)
        .catch((err: unknown) => {
          if (!axios.isCancel(err) && !controller.signal.aborted) {
            setError(err instanceof Error ? err.message : 'Terjadi kesalahan saat memuat jurnal.');
          }
        })
        .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    });
    return () => controller.abort();
  }, [query]);

  return { ...result, loading, error, refetch: fetchData };
}
