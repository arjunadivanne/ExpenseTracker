import type { ReactNode } from 'react'
import { classNames } from '../lib/format'

interface KpiCardProps {
  title: string
  value: string
  subtitle?: string
  icon?: ReactNode
  accent?: 'default' | 'emerald' | 'amber' | 'rose'
}

export function KpiCard({ title, value, subtitle, icon, accent = 'default' }: KpiCardProps) {
  const accentClasses = {
    default: 'text-[var(--ink)]',
    emerald: 'text-[var(--accent)]',
    amber: 'text-amber-700 dark:text-amber-400',
    rose: 'text-rose-700 dark:text-rose-400',
  }[accent]

  return (
    <div className="editorial-card p-5">
      <div className="flex items-center justify-between gap-2 mb-2">
        <span className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[var(--ink-muted)]">
          {title}
        </span>
        {icon && <span className="text-[var(--ink-muted)]">{icon}</span>}
      </div>
      <div className={classNames('text-2xl md:text-3xl font-bold tabular-nums tracking-tight', accentClasses)}>
        {value}
      </div>
      {subtitle && <div className="mt-1.5 text-xs text-[var(--ink-muted)]">{subtitle}</div>}
    </div>
  )
}
