import { useEffect, useState } from 'react';
import { getOpeningBalanceAccounts } from '../api/openingBalance.api';
import type { OpeningBalanceAccount } from '../types/openingBalance.types';

export function useOpeningBalanceAccounts() {
  const [accounts, setAccounts] = useState<OpeningBalanceAccount[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();

    async function load() {
      try {
        setIsLoading(true);
        setError(null);
        const result = await getOpeningBalanceAccounts(controller.signal);
        if (!controller.signal.aborted) setAccounts(result);
      } catch (err) {
        if (!controller.signal.aborted) setError(err instanceof Error ? err.message : 'Gagal memuat akun.');
      } finally {
        if (!controller.signal.aborted) setIsLoading(false);
      }
    }

    void load();
    return () => controller.abort();
  }, []);

  return { accounts, isLoading, error };
}
