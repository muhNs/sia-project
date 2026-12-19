import { publicApi } from '@/lib/http'
import type { BranchDashboardSummary, DashboardFiltersResponse, DashboardQuery, DashboardResponse } from '../types/dashboard.types'

export async function getDashboardFilters(signal?: AbortSignal, branchId?: number): Promise<DashboardFiltersResponse> {
  const { data } = await publicApi.get<DashboardFiltersResponse>('/dashboard/filters', { signal, params: { branchId } })
  return data
}

export async function getBranchesDashboard(period: string, signal?: AbortSignal) {
  return (await publicApi.get<BranchDashboardSummary>('/dashboard/branches-summary', { params: { period }, signal })).data
}

export async function getDashboard(params: DashboardQuery, signal?: AbortSignal): Promise<DashboardResponse> {
  const { data } = await publicApi.get<DashboardResponse>('/dashboard', { params, signal })
  return data
}
