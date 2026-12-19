import { Suspense } from 'react';
import { BrowserRouter, Link, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider } from '@/features/auth/components/AuthProvider';
import { RequireAuth } from '@/features/auth/components/RequireAuth';
import { LoginPage } from '@/features/auth/pages/LoginPage';
import { useAuth } from '@/features/auth/authContext';
import { useBranchScope } from '@/features/branches/hooks/useBranchScope';
import { USE_MOCK_API } from '@/shared/config';
import { AppLayout } from '@/components/layout/AppLayout';
import { PAGE_ROUTES, oneBranchPages, scopePages } from '@/constants/navigation';
import { PAGE_COMPONENTS } from '@/routes/pageComponents';

type RoutePage = keyof typeof PAGE_COMPONENTS;

function AccountingPage({ id }: { id: RoutePage }) {
  const { user } = useAuth();
  const { branchId } = useBranchScope();
  if (USE_MOCK_API && ['dashboard', 'coa', 'branches', 'journal-references'].includes(id)) {
    return <main className="flex-1 p-6 text-sm text-slate-600">Halaman ini memerlukan koneksi API. Mode simulasi sedang aktif.</main>;
  }
  if (!USE_MOCK_API && user?.role === 'ADMIN' && !branchId && oneBranchPages.includes(id)) {
    return <main className="flex-1 p-6 text-sm text-slate-600">Pilih cabang pada header untuk melihat data.</main>;
  }
  const Page = PAGE_COMPONENTS[id];
  return <Suspense key={id !== 'dashboard' && scopePages.includes(id) ? branchId ?? 'all' : id} fallback={<PageLoading />}><Page /></Suspense>;
}

function PageLoading() {
  return (
    <div role="status" className="grid min-w-0 flex-1 place-items-center bg-slate-50 p-8" aria-busy="true">
      <div className="flex items-center gap-3 text-sm text-slate-600">
        <progress className="ai-loading-spinner" aria-label="Memuat halaman" /> Memuat halaman…
      </div>
    </div>
  );
}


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
              {(Object.keys(PAGE_COMPONENTS) as RoutePage[])
                .filter((id) => !['users', 'journal-create', 'ai-agent'].includes(id))
                .map((id) => <Route key={id} path={PAGE_ROUTES[id]} element={<AccountingPage id={id} />} />)}
              <Route element={<RequireAuth roles={['ADMIN']} />}>
                <Route path="/users" element={<AccountingPage id="users" />} />
              </Route>
              <Route element={<RequireAuth roles={['ACCOUNTANT']} />}>
                <Route path="/journals/create" element={<AccountingPage id="journal-create" />} />
                <Route path="/ai-agent" element={<AccountingPage id="ai-agent" />} />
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
