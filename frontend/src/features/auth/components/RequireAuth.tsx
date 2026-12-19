import { Link, Navigate, Outlet, useLocation, useOutletContext } from 'react-router-dom';
import type { UserRole } from '../../users/types/user.types';
import { useAuth } from '../authContext';
export function RequireAuth({roles}:{roles?:UserRole[]}) {
  const {user,loading,error,restore} = useAuth();
  const location = useLocation();
  const outletContext = useOutletContext();
  if (loading) return <div className="p-8">Memulihkan sesi...</div>;
  if (error) return <div className="p-8 text-red-700">{error}<button className="ml-4 underline" onClick={()=>void restore()}>Coba lagi</button></div>;
  if (!user || user.status !== 'ACTIVE') return <Navigate to="/login" replace state={{from:location.pathname+location.search}} />;
  if (roles && !roles.includes(user.role)) return <main className="p-8 text-sm"><p role="alert">Anda tidak memiliki akses ke halaman ini.</p><Link to="/dashboard" className="mt-3 inline-block text-indigo-700 underline">Kembali ke Dashboard</Link></main>;
  return <Outlet context={outletContext} />;
}
