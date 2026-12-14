import { Navigate, Outlet, useLocation } from 'react-router-dom';
import type { UserRole } from '../../users/types/user.types';
import { useAuth } from '../authContext';
export function RequireAuth({roles}:{roles?:UserRole[]}) {
  const {user,loading,error,restore} = useAuth();
  const location = useLocation();
  if (loading) return <div className="p-8">Memulihkan sesi...</div>;
  if (error) return <div className="p-8 text-red-700">{error}<button className="ml-4 underline" onClick={()=>void restore()}>Coba lagi</button></div>;
  if (!user) return <Navigate to="/login" replace state={{from:location.pathname+location.search}} />;
  if (roles && !roles.includes(user.role)) return <div className="p-8">Akses terbatas untuk role {roles.join(', ')}.</div>;
  return <Outlet />;
}
