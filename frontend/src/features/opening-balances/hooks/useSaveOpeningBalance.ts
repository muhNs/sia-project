import { useState } from 'react';
import { saveOpeningBalanceDraft } from '../api/openingBalance.api';
import type {
  OpeningBalanceDraftPayload,
  OpeningBalanceSavedDraft,
} from '../types/openingBalance.types';

export function useSaveOpeningBalance() {
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<OpeningBalanceSavedDraft | null>(null);

  async function save(payload: OpeningBalanceDraftPayload) {
    try {
      setIsSaving(true);
      setError(null);
      const response = await saveOpeningBalanceDraft(payload);
      setResult(response);
      return response;
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Gagal menyimpan saldo awal.';
      setError(message);
      throw err;
    } finally {
      setIsSaving(false);
    }
  }

  function clearResult() {
    setResult(null);
  }

  return { save, isSaving, error, result, clearResult };
}
