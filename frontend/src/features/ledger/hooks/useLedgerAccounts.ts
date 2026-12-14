import { useEffect, useState } from 'react';
import { getLedgerAccounts } from '../api/ledger.api';
import type { LedgerAccountOption } from '../types/ledger.types';

export function useLedgerAccounts() {
  const [accounts, setAccounts] = useState<LedgerAccountOption[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();

    getLedgerAccounts(controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) setAccounts(result);
      })
      .catch((requestError: unknown) => {
        if (!controller.signal.aborted) {
          setError(requestError instanceof Error ? requestError.message : 'Gagal mengambil daftar akun.');
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsLoading(false);
      });

    return () => controller.abort();
  }, []);

  return { accounts, isLoading, error };
}
