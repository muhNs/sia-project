import { useCallback, useEffect, useState } from 'react';
import type { ReactNode } from 'react';
import type { User } from '../../users/types/user.types';
import { getSession, login, logout } from '../api/auth.api';
import { subscribeToSessionExpiry } from '@/lib/http';
import { AuthContext } from '../authContext';
import { errorMessage } from '../../../shared/api/http';
export function AuthProvider({children}:{children:ReactNode}) {
  const [user,setUser] = useState<User|null>(null);
  const [loading,setLoading] = useState(true);
  const [error,setError] = useState('');
  const restore = useCallback(async () => {
    try { setUser(await getSession()); setError(''); }
    catch(error) { setError(errorMessage(error)); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => {
    let active = true;
    getSession()
      .then((session) => { if (active) { setUser(session); setError(''); } })
      .catch((sessionError: unknown) => { if (active) setError(errorMessage(sessionError)); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);
  useEffect(() => subscribeToSessionExpiry(() => { setUser(null); setError(''); }), []);
  async function signIn(email:string,password:string) { setUser(await login(email,password)); setError(''); }
  async function signOut() { try { await logout(); } finally { setUser(null); } }
  return <AuthContext.Provider value={{user,loading,error,signIn,signOut,restore}}>{children}</AuthContext.Provider>;
}
