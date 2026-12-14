import type { ReactNode } from 'react'

interface PageShellProps {
  title: string
  subtitle?: string
  action?: ReactNode
  children: ReactNode
}

export const PageShell = ({ action, children }: PageShellProps) => {
  return (
    <main className="flex-1 flex flex-col overflow-y-auto custom-scrollbar text-gray-900 p-4 sm:p-6 space-y-5 min-w-0">
      {action && <div className="flex justify-end">{action}</div>}

      {children}
    </main>
  )
}
