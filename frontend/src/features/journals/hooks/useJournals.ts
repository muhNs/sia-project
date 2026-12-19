import { useCallback } from 'react';
import { useApiRead } from '@/shared/api/useApiRead';
import { getJournals } from '../api/journal.api';
import type { JournalListQuery, PaginatedJournalResult } from '../types/journal.types';

export function useJournals(query: JournalListQuery) {
  const invalid = query.dateFrom && query.dateTo && query.dateFrom > query.dateTo;
  const load = useCallback((signal: AbortSignal) => invalid ? Promise.resolve(null) : getJournals(query, signal), [query, invalid]);
  const { data, loading, error, reload } = useApiRead(load);
  const empty: PaginatedJournalResult = {
    items: [], page: query.page, pageSize: query.pageSize, total: 0, draftCount: 0, postedCount: 0,
  };
  return { ...(data ?? empty), loading: !invalid && loading, error, refetch: reload };
}
