import { Suspense } from 'react';
import { BrowserRouter, Link, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider } from '@/features/auth/components/AuthProvider';
import { RequireAuth } from '@/features/auth/components/RequireAuth';
import { LoginPage } from '@/features/auth/pages/LoginPage';
import { AppLayout } from '@/components/layout/AppLayout';
import { PAGE_ROUTES } from '@/constants/navigation';
import { PAGE_COMPONENTS } from '@/routes/pageComponents';

const UserManagementPage = PAGE_COMPONENTS.users;

function PageLoading() {
  return (
    <div role="status" className="grid min-w-0 flex-1 place-items-center bg-slate-50 p-8" aria-busy="true">
      <div className="flex items-center gap-3 text-sm text-slate-600">
        <progress className="ai-loading-spinner" aria-label="Memuat halaman" /> Memuat halaman…
      </div>
    </div>
  );
}

const loadPage = (Page: (typeof PAGE_COMPONENTS)[keyof typeof PAGE_COMPONENTS]) => (
  <Suspense fallback={<PageLoading />}><Page /></Suspense>
);

function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route index element={<Navigate to="/login" replace />} />
          <Route path="/login" element={<LoginPage />} />
          <Route element={<RequireAuth />}>
            <Route element={<AppLayout />}>
              <Route path="/kelola-coa" element={<Navigate to="/coa" replace />} />
              <Route path="/jurnal" element={<Navigate to="/ai-agent" replace />} />
              <Route path="/jurnal/ai-agent" element={<Navigate to="/ai-agent" replace />} />
              {Object.entries(PAGE_COMPONENTS)
                .filter(([id]) => id !== 'users')
                .map(([id, Page]) => (
                  <Route key={id} path={PAGE_ROUTES[id as keyof typeof PAGE_ROUTES]} element={loadPage(Page)} />
                ))}
              <Route element={<RequireAuth roles={['ADMIN']} />}>
                <Route path="/users" element={loadPage(UserManagementPage)} />
              </Route>
              <Route path="*" element={<main className="p-8"><h1 className="text-2xl font-bold">Halaman tidak ditemukan</h1><Link to="/dashboard" className="text-blue-600 underline">Kembali ke dashboard</Link></main>} />
            </Route>
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;
