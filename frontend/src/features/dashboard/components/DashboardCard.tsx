import { useId, type ReactNode } from 'react'

interface DashboardCardProps {
  title: string
  subtitle?: string
  action?: ReactNode
  className?: string
  children: ReactNode
}

export function DashboardCard({ title, subtitle, action, className = '', children }: DashboardCardProps) {
  const titleId = useId()
  return (
    <section
      aria-labelledby={titleId}
      className={`min-w-0 rounded-2xl border border-[#e3e8f3] bg-white p-4 shadow-xs ${className}`}
    >
      <header className="mb-3 flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h2 id={titleId} className="text-[16px] leading-tight font-bold tracking-tight text-[#151934]">{title}</h2>
          {subtitle && <p className="mt-1 text-xs text-slate-600">{subtitle}</p>}
        </div>
        {action}
      </header>
      {children}
    </section>
  )
}

export function WidgetNotice({ children, inline = false }: { children: ReactNode; inline?: boolean }) {
  return (
    <p className={inline
      ? 'mt-2 text-[11px] leading-relaxed text-slate-600'
      : 'rounded-xl bg-[#f5f6fc] px-3 py-4 text-xs leading-relaxed text-slate-600'}
    >
      {children}
    </p>
  )
}
