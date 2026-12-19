import { useCallback, useState, type ReactNode } from 'react';
import { useAuth } from '@/features/auth/authContext';
import { USE_MOCK_API } from '@/shared/config';
import { useApiRead } from '@/shared/api/useApiRead';
import { getAllBranches } from '../api/branch.api';
import { BranchScopeContext } from '../hooks/useBranchScope';

export function BranchScopeProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const admin = user?.role === 'ADMIN';
  const [selectedId, selectBranch] = useState<number>();
  const load = useCallback((signal: AbortSignal) => admin && !USE_MOCK_API ? getAllBranches(signal) : Promise.resolve([]), [admin]);
  const { data, loading, error, reload } = useApiRead(load);
  const branchId = admin && selectedId && selectedId > 0 ? selectedId : undefined;
  return <BranchScopeContext.Provider value={{ branchId, selectBranch, branches: data ?? [], loading, error, reload }}>
    {children}
  </BranchScopeContext.Provider>;
}
