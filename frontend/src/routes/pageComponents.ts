import { lazy, type ComponentType, type LazyExoticComponent } from 'react';
import type { PageId } from '@/types/navigation';

type LazyPage = LazyExoticComponent<ComponentType>;

export const PAGE_COMPONENTS: Record<Exclude<PageId, 'chat'>, LazyPage> = {
  dashboard: lazy(() => import('@/features/dashboard/pages/Dashboard').then((module) => ({ default: module.Dashboard }))),
  branches: lazy(() => import('@/features/branches/pages/BranchesPage').then((module) => ({ default: module.BranchesPage }))),
  'journal-references': lazy(() => import('@/features/journal-references/pages/JournalReferencesPage').then((module) => ({ default: module.JournalReferencesPage }))),
  users: lazy(() => import('@/features/users/pages/UserManagementPage').then((module) => ({ default: module.UserManagementPage }))),
  coa: lazy(() => import('@/features/coa/pages/CoAPage').then((module) => ({ default: module.CoAPage }))),
  journals: lazy(() => import('@/features/journals/pages/JournalListPage').then((module) => ({ default: module.JournalListPage }))),
  'journal-create': lazy(() => import('@/features/journals/pages/CreateJournalPage').then((module) => ({ default: module.CreateJournalPage }))),
  'saldo-awal': lazy(() => import('@/features/opening-balances/pages/OpeningBalancePage').then((module) => ({ default: module.OpeningBalancePage }))),
  'ai-agent': lazy(() => import('@/features/ai-agent/pages/AgentPage').then((module) => ({ default: module.AgentPage }))),
  ledger: lazy(() => import('@/features/ledger/pages/LedgerPage').then((module) => ({ default: module.LedgerPage }))),
  neraca: lazy(() => import('@/features/reports/pages/Neraca').then((module) => ({ default: module.Neraca }))),
  'laba-rugi': lazy(() => import('@/features/reports/pages/LabaRugi').then((module) => ({ default: module.LabaRugi }))),
  'arus-kas': lazy(() => import('@/features/reports/pages/ArusKas').then((module) => ({ default: module.ArusKas }))),
};
