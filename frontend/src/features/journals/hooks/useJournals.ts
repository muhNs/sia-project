import { useCallback, useState } from 'react';
import { useApiRead } from '@/shared/api/useApiRead';
import { getJournals } from '../api/journal.api';
import type { JournalListQuery, JournalSummary, PaginatedJournalResult } from '../types/journal.types';

export function useJournals(query: JournalListQuery) {
  const invalid = query.dateFrom && query.dateTo && query.dateFrom > query.dateTo;
  const filterKey = JSON.stringify([query.branchId, query.search, query.dateFrom, query.dateTo, query.status, query.source, query.accountCode]);
  const [lastSummary, setLastSummary] = useState<{ filterKey: string; data: JournalSummary }>();
  const load = useCallback(async (signal: AbortSignal) => {
    if (invalid) return null;
    const page = await getJournals(query, signal);
    if (!signal.aborted) setLastSummary({ filterKey, data: page });
    return page;
  }, [query, invalid, filterKey]);
  const { data, loading, error, reload } = useApiRead(load);
  const empty: PaginatedJournalResult = {
    items: [], page: query.page, pageSize: query.pageSize, total: 0, draftCount: 0, postedCount: 0,
    postedTotalDebit: '0.00', postedTotalCredit: '0.00',
  };
  const summary = error || invalid || lastSummary?.filterKey !== filterKey ? undefined : lastSummary?.data;
  return { ...(data ?? empty), summary, loading: !invalid && loading, error, refetch: reload };
}
