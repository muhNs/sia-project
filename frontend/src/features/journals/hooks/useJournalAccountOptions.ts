import { useEffect, useState } from 'react';
import axios from 'axios';
import { getJournalAccountOptions } from '../api/journal.api';
import type { AccountOption } from '../types/journal.types';

export function useJournalAccountOptions(branchId?: number, enabled = true, includeInactive = false) {
  const [accounts, setAccounts] = useState<AccountOption[]>([]);
  const [loading, setLoading] = useState(enabled);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    getJournalAccountOptions(includeInactive, controller.signal, branchId)
      .then((data) => { if (!controller.signal.aborted) setAccounts(data); })
      .catch((err: unknown) => {
        if (!axios.isCancel(err) && !controller.signal.aborted) {
          setError(err instanceof Error ? err.message : 'Gagal memuat akun.');
        }
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [branchId, enabled, includeInactive]);

  return { accounts, loading, error };
}
