import { createContext, useContext } from 'react';
import type { User } from '../users/types/user.types';
export interface AuthState { user: User | null; loading: boolean; error: string; signIn: (email:string,password:string)=>Promise<void>; signOut:()=>Promise<void>; restore:()=>Promise<void> }
export const AuthContext = createContext<AuthState | null>(null);
export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error('AuthProvider belum dipasang.');
  return context;
}
