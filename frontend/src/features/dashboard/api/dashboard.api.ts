import { publicApi } from '@/lib/http'
import type { DashboardFiltersResponse, DashboardQuery, DashboardResponse } from '../types/dashboard.types'

export async function getDashboardFilters(signal?: AbortSignal): Promise<DashboardFiltersResponse> {
  const { data } = await publicApi.get<DashboardFiltersResponse>('/dashboard/filters', { signal })
  return data
}

export async function getDashboard(params: DashboardQuery, signal?: AbortSignal): Promise<DashboardResponse> {
  const { data } = await publicApi.get<DashboardResponse>('/dashboard', { params, signal })
  return data
}
