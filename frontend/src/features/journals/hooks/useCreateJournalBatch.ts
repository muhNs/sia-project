import { useState } from 'react';
import { createJournalDraftBatch } from '../api/journal.api';
import type { CreateJournalBatchRequest, CreateJournalBatchResponse } from '../types/journal.types';

export function useCreateJournalBatch() {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save(payload: CreateJournalBatchRequest): Promise<CreateJournalBatchResponse> {
    setSaving(true);
    setError(null);
    try {
      return await createJournalDraftBatch(payload);
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Gagal menyimpan jurnal.';
      setError(message);
      throw err;
    } finally {
      setSaving(false);
    }
  }

  return { save, saving, error, clearError: () => setError(null) };
}
