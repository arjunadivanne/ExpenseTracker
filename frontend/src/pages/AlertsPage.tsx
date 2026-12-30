import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, Check, HelpCircle } from 'lucide-react'
import { apiRequest, scopeQuery } from '../lib/api'
import { formatINR, formatShortDate } from '../lib/format'
import { useScope } from '../contexts/ScopeContext'

interface AlertTx {
  id: string
  tx_date: string
  merchant_normalized: string
  description_raw: string
  upi_handle?: string | null
  amount: number
  category_id: string
  category_name: string
  anomaly_kind?: string | null
  anomaly_reason?: string | null
}

interface Category {
  id: string
  name: string
}

export function AlertsPage() {
  const { householdId } = useScope()
  const queryClient = useQueryClient()
  const qs = scopeQuery(householdId)

  const { data, isLoading } = useQuery<{
    anomaly_count: number
    uncategorized_count: number
    anomalies: AlertTx[]
    uncategorized: AlertTx[]
  }>({
    queryKey: ['alerts', householdId],
    queryFn: () => apiRequest(`/api/alerts${qs ? `?${qs}` : ''}`),
  })

  const { data: categories = [] } = useQuery<Category[]>({
    queryKey: ['categories', householdId],
    queryFn: () => apiRequest(`/api/categories${qs ? `?${qs}` : ''}`),
  })

  const dismissMutation = useMutation({
    mutationFn: (id: string) => apiRequest(`/api/alerts/${id}/dismiss`, { method: 'POST' }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['alerts'] })
      void queryClient.invalidateQueries({ queryKey: ['analytics-summary'] })
      void queryClient.invalidateQueries({ queryKey: ['forecast'] })
    },
  })

  const categorizeMutation = useMutation({
    mutationFn: ({ id, category_id }: { id: string; category_id: string }) =>
      apiRequest(`/api/transactions/${id}`, {
        method: 'PATCH',
        body: JSON.stringify({ category_id, save_rule: true }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['alerts'] })
      void queryClient.invalidateQueries({ queryKey: ['transactions'] })
      void queryClient.invalidateQueries({ queryKey: ['analytics-summary'] })
    },
  })

  if (isLoading) return <div className="py-12 text-center text-sm text-[var(--ink-muted)]">Loading alerts...</div>

  return (
    <div className="space-y-6">
      <div className="border-b editorial-line pb-5">
        <h1 className="font-display text-3xl md:text-4xl tracking-tight text-[var(--accent)] uppercase">
          Alerts
        </h1>
        <p className="text-sm text-[var(--ink-muted)] mt-1">
          {data?.anomaly_count ?? 0} unusual payment(s) · {data?.uncategorized_count ?? 0} uncategorized
        </p>
      </div>

      {/* Unusual Payments */}
      <div className="editorial-card p-6">
        <h2 className="text-base font-bold flex items-center gap-2 mb-4">
          <AlertTriangle className="h-4 w-4 text-[var(--accent)]" />
          Unusual Payments
        </h2>
        {!data?.anomalies.length ? (
          <p className="text-sm text-[var(--ink-muted)] py-4">Everything looks normal right now.</p>
        ) : (
          <div className="divide-y editorial-line">
            {data.anomalies.map((tx) => (
              <div key={tx.id} className="py-4 flex flex-wrap items-start justify-between gap-4">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-bold">{tx.merchant_normalized}</span>
                    <span className="rounded-full bg-[var(--accent)]/15 border border-[var(--accent)]/40 px-2.5 py-0.5 text-[11px] font-semibold text-[var(--accent)] capitalize">
                      {(tx.anomaly_kind || 'unusual').replace(/_/g, ' ')}
                    </span>
                  </div>
                  <p className="text-sm text-[var(--ink-muted)] mt-1">{tx.anomaly_reason}</p>
                  <p className="text-xs opacity-65 mt-1">
                    {formatShortDate(tx.tx_date)} · {tx.category_name} · {tx.description_raw}
                  </p>
                </div>
                <div className="flex items-center gap-3">
                  <span className="text-lg font-bold tabular-nums">{formatINR(tx.amount)}</span>
                  <button
                    type="button"
                    onClick={() => dismissMutation.mutate(tx.id)}
                    className="inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium editorial-pill"
                  >
                    <Check className="h-3.5 w-3.5" />
                    Looks normal
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Uncategorized Review */}
      <div className="editorial-card p-6">
        <h2 className="text-base font-bold flex items-center gap-2 mb-4">
          <HelpCircle className="h-4 w-4 text-[var(--ink-muted)]" />
          Uncategorized Review (auto-saves rule)
        </h2>
        {!data?.uncategorized.length ? (
          <p className="text-sm text-[var(--ink-muted)] py-4">Every transaction is categorized!</p>
        ) : (
          <div className="divide-y editorial-line">
            {data.uncategorized.map((tx) => (
              <div key={tx.id} className="py-3 flex flex-wrap items-center justify-between gap-4">
                <div className="min-w-0 flex-1">
                  <div className="font-semibold">{tx.merchant_normalized}</div>
                  <div className="text-xs text-[var(--ink-muted)] truncate max-w-lg">
                    {formatShortDate(tx.tx_date)} · {tx.upi_handle || tx.description_raw}
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  <span className="font-bold tabular-nums">{formatINR(tx.amount)}</span>
                  <select
                    defaultValue=""
                    onChange={(e) => {
                      if (e.target.value) categorizeMutation.mutate({ id: tx.id, category_id: e.target.value })
                    }}
                    className="px-2.5 py-1.5 text-xs font-medium editorial-input"
                  >
                    <option value="" disabled>Pick category...</option>
                    {categories.map((c) => (
                      <option key={c.id} value={c.id}>{c.name}</option>
                    ))}
                  </select>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
