import { AlertTriangle } from 'lucide-react'

export function CategoryBadge({ name, color }: { name: string; color?: string }) {
  const hex = color || '#64748b'
  return (
    <span
      className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium border"
      style={{
        backgroundColor: `${hex}18`,
        borderColor: `${hex}45`,
        color: hex,
      }}
    >
      <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: hex }} />
      {name}
    </span>
  )
}

export function AnomalyBadge({ reason }: { reason?: string | null }) {
  return (
    <span
      title={reason || 'Unusual payment detected'}
      className="inline-flex items-center gap-1 rounded-full bg-[var(--accent)]/15 border border-[var(--accent)]/40 px-2 py-0.5 text-[11px] font-semibold text-[var(--accent)]"
    >
      <AlertTriangle className="h-3 w-3" />
      Unusual
    </span>
  )
}
