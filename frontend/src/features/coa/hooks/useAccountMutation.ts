import { useState } from 'react';
import { getApiErrorMessage } from '../../../lib/http';
import { createAccount, deleteAccount, updateAccount } from '../api/coa.api';
import type { CreateAccountRequest, UpdateAccountRequest } from '../types/coa.types';

export function useAccountMutation() {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  async function run<T>(action: () => Promise<T>, fallbackMessage: string): Promise<T> {
    setSaving(true);
    setError('');

    try {
      return await action();
    } catch (err) {
      setError(getApiErrorMessage(err, fallbackMessage));
      throw err;
    } finally {
      setSaving(false);
    }
  }

  return {
    saving,
    error,
    clearError: () => setError(''),
    create: (payload: CreateAccountRequest) =>
      run(() => createAccount(payload), 'Gagal menambahkan akun.'),
    update: (accountCode: string, payload: UpdateAccountRequest) =>
      run(() => updateAccount(accountCode, payload), 'Gagal memperbarui akun.'),
    remove: (accountCode: string) =>
      run(() => deleteAccount(accountCode), 'Gagal menghapus akun.'),
  };
}
