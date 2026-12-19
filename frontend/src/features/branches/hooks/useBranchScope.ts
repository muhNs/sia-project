import { createContext, useContext } from 'react';
import type { Branch } from '../types/branch.types';

export const BranchScopeContext = createContext<{
  branchId?: number;
  selectBranch: (id?: number) => void;
  branches: Branch[];
  loading: boolean;
  error?: string;
  reload: () => void;
} | null>(null);

export function useBranchScope() {
  const scope = useContext(BranchScopeContext);
  if (!scope) throw new Error('BranchScopeProvider wajib tersedia.');
  return scope;
}
