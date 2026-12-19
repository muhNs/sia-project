import { useEffect, useState } from 'react';
import { getLedgerAccounts } from '../api/ledger.api';
import type { LedgerAccountOption } from '../types/ledger.types';

export function useLedgerAccounts(branchId?: number) {
  const [accounts, setAccounts] = useState<LedgerAccountOption[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();

    getLedgerAccounts(controller.signal, branchId)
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
  }, [branchId]);

  return { accounts, isLoading, error };
}
