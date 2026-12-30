import { FormEvent, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CalendarClock, Trash2, TrendingUp } from 'lucide-react'
import { apiRequest, scopeQuery } from '../lib/api'
import { formatINR, formatMonthLabel } from '../lib/format'
import { useScope } from '../contexts/ScopeContext'
import { KpiCard } from '../components/KpiCard'

interface ForecastData {
  target_month: string
  exclude_anomalies: boolean
  predicted_total: number
  predicted_low: number
  predicted_high: number
  confidence_level: 'low' | 'medium' | 'high'
  recurring_total: number
  variable_total: number
  category_breakdown: Array<{
    category_slug: string
    category_name: string
    color: string
    predicted_amount: number
    recurring_amount: number
    variable_amount: number
    last_month_actual: number
    historical_avg: number
  }>
  recurring_items: Array<{
    merchant: string
    category_name: string
    estimated_amount: number
    typical_day: number
    months_seen: number
  }>
  methodology: {
    method: string
    months_analyzed: number
    note: string
  }
}

interface BudgetRow {
  id: string
  category_id: string | null
  category_name: string
  month: string
  amount: number
}

export function ForecastPage() {
  const { householdId } = useScope()
  const queryClient = useQueryClient()
  const [excludeAnomalies, setExcludeAnomalies] = useState(true)
  const [budgetAmt, setBudgetAmt] = useState('')
  const [budgetCatId, setBudgetCatId] = useState('')

  const qs = scopeQuery(householdId)
  const { data: forecast, isLoading } = useQuery<ForecastData>({
    queryKey: ['forecast', householdId, excludeAnomalies],
    queryFn: () =>
      apiRequest<ForecastData>(
        `/api/forecast?exclude_anomalies=${excludeAnomalies}${qs ? `&${qs}` : ''}`
      ),
  })

  const { data: categories = [] } = useQuery<Array<{ id: string; name: string }>>({
    queryKey: ['categories', householdId],
    queryFn: () => apiRequest(`/api/categories${qs ? `?${qs}` : ''}`),
  })

  const { data: budgets = [] } = useQuery<BudgetRow[]>({
    queryKey: ['budgets', householdId],
    queryFn: () => apiRequest(`/api/budgets${qs ? `?${qs}` : ''}`),
  })

  const saveBudgetMutation = useMutation({
    mutationFn: () =>
      apiRequest('/api/budgets', {
        method: 'POST',
        body: JSON.stringify({
          household_id: householdId,
          category_id: budgetCatId || null,
          month: forecast?.target_month || `${new Date().toISOString().slice(0, 7)}-01`,
          amount: Number(budgetAmt),
        }),
      }),
    onSuccess: () => {
      setBudgetAmt('')
      setBudgetCatId('')
      void queryClient.invalidateQueries({ queryKey: ['budgets'] })
    },
  })

  const deleteBudgetMutation = useMutation({
    mutationFn: (id: string) => apiRequest(`/api/budgets/${id}`, { method: 'DELETE' }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['budgets'] }),
  })

  const onBudgetSubmit = (e: FormEvent) => {
    e.preventDefault()
    if (Number(budgetAmt) > 0) saveBudgetMutation.mutate()
  }

  if (isLoading || !forecast) {
    return <div className="py-12 text-center text-sm text-[var(--ink-muted)]">Computing spending forecast...</div>
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b editorial-line pb-5">
        <div>
          <h1 className="font-display text-3xl md:text-4xl tracking-tight text-[var(--accent)] uppercase">
            Forecast
          </h1>
          <p className="text-sm text-[var(--ink-muted)] mt-1">
            Estimated spending for <strong>{formatMonthLabel(forecast.target_month)}</strong>
          </p>
        </div>
        <label className="inline-flex items-center gap-2 rounded-full border editorial-line bg-[var(--surface)] px-4 py-2 text-sm cursor-pointer">
          <input
            type="checkbox"
            checked={excludeAnomalies}
            onChange={(e) => setExcludeAnomalies(e.target.checked)}
            className="accent-[var(--accent)]"
          />
          Exclude one-off unusual payments
        </label>
      </div>

      {/* KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          title="Predicted Total"
          value={formatINR(forecast.predicted_total)}
          subtitle={`Confidence: ${forecast.confidence_level.toUpperCase()}`}
          icon={<TrendingUp className="h-4 w-4" />}
          accent="emerald"
        />
        <KpiCard
          title="Expected Range"
          value={`${formatINR(forecast.predicted_low)} – ${formatINR(forecast.predicted_high)}`}
          subtitle="Low to high band"
        />
        <KpiCard
          title="Fixed / Recurring"
          value={formatINR(forecast.recurring_total)}
          subtitle={`${forecast.recurring_items.length} recurring bill(s)`}
        />
        <KpiCard
          title="Variable Spending"
          value={formatINR(forecast.variable_total)}
          subtitle="Food, shopping, transport, etc."
        />
      </div>

      <div className="border border-[var(--accent)]/40 bg-[var(--accent)]/10 px-4 py-3 text-sm">
        <strong>How this is estimated:</strong> {forecast.methodology.note}
      </div>

      {/* Category Breakdown */}
      <div className="editorial-card overflow-hidden">
        <div className="p-5 border-b editorial-line">
          <h2 className="text-base font-bold">Category Forecast Breakdown</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-[var(--bg)] text-xs uppercase text-[var(--ink-muted)] border-b editorial-line">
              <tr>
                <th className="px-4 py-3">Category</th>
                <th className="px-4 py-3 text-right">Last Month</th>
                <th className="px-4 py-3 text-right">Recurring</th>
                <th className="px-4 py-3 text-right">Variable</th>
                <th className="px-4 py-3 text-right">Predicted Next</th>
              </tr>
            </thead>
            <tbody className="divide-y editorial-line">
              {forecast.category_breakdown.map((c) => (
                <tr key={c.category_slug}>
                  <td className="px-4 py-2.5 flex items-center gap-2 font-semibold">
                    <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: c.color }} />
                    {c.category_name}
                  </td>
                  <td className="px-4 py-2.5 text-right tabular-nums text-[var(--ink-muted)]">{formatINR(c.last_month_actual)}</td>
                  <td className="px-4 py-2.5 text-right tabular-nums text-[var(--ink-muted)]">{formatINR(c.recurring_amount)}</td>
                  <td className="px-4 py-2.5 text-right tabular-nums text-[var(--ink-muted)]">{formatINR(c.variable_amount)}</td>
                  <td className="px-4 py-2.5 text-right tabular-nums font-bold text-[var(--accent)]">{formatINR(c.predicted_amount)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Recurring & Budgets */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="editorial-card p-6">
          <h2 className="text-base font-bold flex items-center gap-2 mb-4">
            <CalendarClock className="h-4 w-4 text-[var(--accent)]" />
            Recurring Bills Expected Next Month
          </h2>
          {forecast.recurring_items.length === 0 ? (
            <p className="text-sm text-[var(--ink-muted)]">Upload 2+ months to detect recurring commitments automatically.</p>
          ) : (
            <div className="divide-y editorial-line">
              {forecast.recurring_items.map((r, i) => (
                <div key={i} className="py-2.5 flex items-center justify-between">
                  <div>
                    <div className="font-semibold">{r.merchant}</div>
                    <div className="text-xs text-[var(--ink-muted)]">{r.category_name} · Day ~{r.typical_day} · Seen {r.months_seen} mo</div>
                  </div>
                  <span className="font-bold tabular-nums">{formatINR(r.estimated_amount)}</span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="editorial-card p-6 space-y-4">
          <h2 className="text-base font-bold">Monthly Budgets</h2>
          <form onSubmit={onBudgetSubmit} className="flex flex-wrap gap-2">
            <select
              value={budgetCatId}
              onChange={(e) => setBudgetCatId(e.target.value)}
              className="flex-1 min-w-[140px] px-2.5 py-2 text-sm editorial-input"
            >
              <option value="">Total Monthly Budget</option>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>{c.name}</option>
              ))}
            </select>
            <input
              type="number"
              required
              min="1"
              value={budgetAmt}
              onChange={(e) => setBudgetAmt(e.target.value)}
              placeholder="Amount (₹)"
              className="w-32 px-2.5 py-2 text-sm editorial-input"
            />
            <button type="submit" className="rounded-full px-4 py-2 text-sm font-semibold editorial-pill-solid">
              Set
            </button>
          </form>

          <div className="divide-y editorial-line">
            {budgets.length === 0 ? (
              <p className="text-sm text-[var(--ink-muted)] py-2">No budgets set yet.</p>
            ) : (
              budgets.map((b) => (
                <div key={b.id} className="py-2.5 flex items-center justify-between text-sm">
                  <div>
                    <div className="font-semibold">{b.category_name}</div>
                    <div className="text-xs text-[var(--ink-muted)]">{formatMonthLabel(b.month)}</div>
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="font-bold tabular-nums">{formatINR(b.amount)}</span>
                    <button
                      type="button"
                      onClick={() => deleteBudgetMutation.mutate(b.id)}
                      className="text-[var(--ink-muted)] hover:text-[var(--accent)]"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
