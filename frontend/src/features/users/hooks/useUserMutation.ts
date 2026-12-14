import { useState } from 'react';
import { createUser, updateUser, updateUserStatus } from '../api/user.api';
import type {
  CreateUserPayload,
  UpdateUserPayload,
  UpdateUserStatusPayload,
  User,
} from '../types/user.types';

export function useUserMutation() {
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run<T>(action: () => Promise<T>) {
    setIsSubmitting(true);
    setError(null);
    try {
      return await action();
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Terjadi kesalahan.';
      setError(message);
      throw err;
    } finally {
      setIsSubmitting(false);
    }
  }

  return {
    isSubmitting,
    error,
    clearError: () => setError(null),
    create: (payload: CreateUserPayload) => run(() => createUser(payload)),
    update: (id: number, payload: UpdateUserPayload) => run(() => updateUser(id, payload)),
    updateStatus: (id: number, payload: UpdateUserStatusPayload) =>
      run<User>(() => updateUserStatus(id, payload)),
  };
}
