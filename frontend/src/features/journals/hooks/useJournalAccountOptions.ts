import { useEffect, useState } from 'react';
import axios from 'axios';
import { getJournalAccountOptions } from '../api/journal.api';
import type { AccountOption } from '../types/journal.types';

export function useJournalAccountOptions() {
  const [accounts, setAccounts] = useState<AccountOption[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    getJournalAccountOptions(false, controller.signal)
      .then((data) => { if (!controller.signal.aborted) setAccounts(data); })
      .catch((err: unknown) => {
        if (!axios.isCancel(err) && !controller.signal.aborted) {
          setError(err instanceof Error ? err.message : 'Gagal memuat akun.');
        }
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, []);

  return { accounts, loading, error };
}
