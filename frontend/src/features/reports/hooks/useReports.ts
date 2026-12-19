import { useCallback, useEffect, useState } from 'react'
import { isAxiosError } from 'axios'
import { getApiErrorMessage } from '@/lib/http'
import { useBranchScope } from '@/features/branches/hooks/useBranchScope'
import { getBalanceSheet, getProfitLoss } from '../api/report.api'

type ReportResult<T> = { key: string; data: T; error?: never; requiresLogin?: never }
  | { key: string; data: null; error: string; requiresLogin: boolean }

function useReport<T>(key: string, load: (signal: AbortSignal) => Promise<T>) {
  const [revision, setRevision] = useState(0)
  const requestKey = `${key}:${revision}`
  const [result, setResult] = useState<ReportResult<T> | null>(null)
  const retry = useCallback(() => setRevision(value => value + 1), [])

  useEffect(() => {
    const controller = new AbortController()
    void load(controller.signal)
      .then(data => {
        if (!controller.signal.aborted) setResult({ key: requestKey, data })
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        setResult({
          key: requestKey,
          data: null,
          error: getApiErrorMessage(error, 'Gagal memuat laporan.'),
          requiresLogin: isAxiosError(error) && error.response?.status === 401,
        })
      })
    return () => controller.abort()
  }, [load, requestKey])

  const current = result?.key === requestKey ? result : null
  return {
    data: current?.data ?? null,
    error: current?.error ?? '',
    requiresLogin: current?.requiresLogin ?? false,
    loading: current === null,
    retry,
  }
}

export function useProfitLoss(dateFrom: string, dateTo: string) {
  const { branchId } = useBranchScope()
  const load = useCallback((signal: AbortSignal) => getProfitLoss(dateFrom, dateTo, signal, branchId), [dateFrom, dateTo, branchId])
  return useReport(`${branchId}:${dateFrom}:${dateTo}`, load)
}

export function useBalanceSheet(asOf: string) {
  const { branchId } = useBranchScope()
  const load = useCallback((signal: AbortSignal) => getBalanceSheet(asOf, signal, branchId), [asOf, branchId])
  return useReport(`${branchId}:${asOf}`, load)
}
