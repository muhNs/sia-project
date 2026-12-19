import { useEffect, useMemo, useState } from 'react'
import { isAxiosError } from 'axios'
import { getApiErrorMessage } from '@/lib/http'
import { getDashboard, getDashboardFilters } from '../api/dashboard.api'

type Loader<T> = (signal: AbortSignal) => Promise<T>

function useDashboardRequest<T>(load: Loader<T> | null) {
  const [attempt, setAttempt] = useState(0)
  const request = useMemo(() => ({ load, attempt }), [load, attempt])
  const [result, setResult] = useState<{
    request: typeof request
    data?: T
    error?: string
    requiresLogin?: boolean
  } | null>(null)

  useEffect(() => {
    if (!request.load) return
    const controller = new AbortController()
    void request.load(controller.signal)
      .then(data => {
        if (!controller.signal.aborted) setResult({ request, data })
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        setResult({
          request,
          error: getApiErrorMessage(error, 'Gagal memuat dashboard.'),
          requiresLogin: isAxiosError(error) && error.response?.status === 401,
        })
      })
    return () => controller.abort()
  }, [request])

  const current = result?.request === request ? result : null
  return {
    data: current?.data,
    error: current?.error,
    requiresLogin: current?.requiresLogin,
    loading: Boolean(load && !current),
    retry: () => setAttempt(previous => previous + 1),
  }
}

export function useDashboardFilters(branchId?: number) {
  const load = useMemo(() => (signal: AbortSignal) => getDashboardFilters(signal, branchId), [branchId])
  return useDashboardRequest(load)
}

export function useDashboard(period: string | undefined, branchId: number | undefined, categoryId: string) {
  const load = useMemo(() => period
    ? (signal: AbortSignal) => getDashboard({ period, branchId, categoryId }, signal)
    : null, [period, branchId, categoryId])

  return useDashboardRequest(load)
}
