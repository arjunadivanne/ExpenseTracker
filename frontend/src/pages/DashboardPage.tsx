import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { AlertTriangle, ArrowRight, CalendarClock, TrendingUp, Upload, Wallet } from 'lucide-react'
import { apiRequest, scopeQuery } from '../lib/api'
import { formatINR, formatMonthLabel, formatShortDate } from '../lib/format'
import { useScope } from '../contexts/ScopeContext'
import { KpiCard } from '../components/KpiCard'
import { CategoryDonut, CategorySlice, MonthlyForecastBarChart, MonthlyTrendPoint } from '../components/Charts'
import { AnomalyBadge } from '../components/CategoryBadge'

interface DashboardSummary {
  has_data: boolean
  active_month: string
  available_months?: string[]
  total_spent: number
  total_income: number
  net_cashflow: number
  transaction_count: number
  anomaly_count: number
  uncategorized_count: number
  category_breakdown: CategorySlice[]
  monthly_trend: MonthlyTrendPoint[]
  recent_anomalies: Array<{
    id: string
    tx_date: string
    merchant_normalized: string
    amount: number
    anomaly_reason: string
  }>
  upcoming_recurring: Array<{
    merchant: string
    category_name: string
    estimated_amount: number
    typical_day: number
  }>
  forecast: {
    target_month: string
    predicted_total: number
    predicted_low: number
    predicted_high: number
    confidence_level: string
  }
}

export function DashboardPage() {
  const { householdId, activeHousehold } = useScope()
  const [selectedMonth, setSelectedMonth] = useState<string>('')

  const qs = [scopeQuery(householdId), selectedMonth ? `month=${encodeURIComponent(selectedMonth)}` : '']
    .filter(Boolean)
    .join('&')

  const { data, isLoading, error } = useQuery<DashboardSummary>({
    queryKey: ['analytics-summary', householdId, selectedMonth],
    queryFn: () => apiRequest<DashboardSummary>(`/api/analytics/summary${qs ? `?${qs}` : ''}`),
  })

  if (isLoading) {
    return <div className="py-16 text-center text-sm text-[var(--ink-muted)]">Loading your spending summary...</div>
  }

  if (error) {
    return (
      <div className="border border-rose-500/40 bg-rose-500/10 p-5 text-sm text-rose-700 dark:text-rose-300">
        Failed to load dashboard: {error instanceof Error ? error.message : 'Unknown error'}
      </div>
    )
  }

  if (!data?.has_data) {
    return (
      <div className="editorial-card p-12 md:p-16 text-center">
        <div className="font-display text-3xl md:text-5xl tracking-tight text-[var(--accent)] mb-4">
          {activeHousehold ? activeHousehold.name.toUpperCase() : 'NO STATEMENTS YET'}
        </div>
        <p className="max-w-lg mx-auto text-sm md:text-base text-[var(--ink-muted)] leading-relaxed">
          Upload any HDFC, SBI, ICICI, PhonePe, Paytm, or GPay statement (CSV, Excel, or digital PDF) to auto-categorize spending, catch unusual payments, and forecast next month.
        </p>
        <Link
          to="/upload"
          className="mt-7 inline-flex items-center gap-2 rounded-full px-6 py-3 text-sm font-semibold editorial-pill-solid"
        >
          <Upload className="h-4 w-4" />
          Upload your first statement
        </Link>
      </div>
    )
  }

  const chartData: MonthlyTrendPoint[] = [
    ...data.monthly_trend,
    ...(data.forecast.predicted_total > 0
      ? [{ month: data.forecast.target_month, spent: data.forecast.predicted_total, income: 0, isForecast: true }]
      : []),
  ]

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b editorial-line pb-5">
        <div>
          <h1 className="font-display text-3xl md:text-4xl tracking-tight text-[var(--accent)] uppercase">
            {activeHousehold ? activeHousehold.name : 'Overview'}
          </h1>
          <p className="text-sm text-[var(--ink-muted)] mt-1">
            {formatMonthLabel(data.active_month)} · {data.transaction_count} transactions
          </p>
        </div>

        {(data.available_months?.length || 0) > 1 && (
          <select
            value={selectedMonth || data.active_month}
            onChange={(e) => setSelectedMonth(e.target.value)}
            className="rounded-full px-4 py-1.5 text-sm font-medium editorial-input"
          >
            {data.available_months?.map((m) => (
              <option key={m} value={m}>
                {formatMonthLabel(m)}
              </option>
            ))}
          </select>
        )}
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          title="Total Spent"
          value={formatINR(data.total_spent)}
          subtitle={formatMonthLabel(data.active_month)}
          icon={<Wallet className="h-4 w-4" />}
        />
        <KpiCard
          title="Net Cashflow"
          value={formatINR(data.net_cashflow)}
          subtitle={`Income: ${formatINR(data.total_income)}`}
          accent={data.net_cashflow >= 0 ? 'emerald' : 'rose'}
        />
        <KpiCard
          title={`Next Month Est. (${formatMonthLabel(data.forecast.target_month)})`}
          value={formatINR(data.forecast.predicted_total)}
          subtitle={`Range: ${formatINR(data.forecast.predicted_low)} – ${formatINR(data.forecast.predicted_high)} · ${data.forecast.confidence_level} conf.`}
          icon={<TrendingUp className="h-4 w-4" />}
          accent="emerald"
        />
        <KpiCard
          title="Flagged Payments"
          value={String(data.anomaly_count)}
          subtitle={`${data.uncategorized_count} uncategorized to review`}
          icon={<AlertTriangle className="h-4 w-4" />}
          accent={data.anomaly_count > 0 ? 'amber' : 'default'}
        />
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <div className="editorial-card p-6">
          <h2 className="text-base font-bold mb-4">Spending by Category</h2>
          <CategoryDonut data={data.category_breakdown} />
        </div>
        <div className="editorial-card p-6">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-bold">Monthly Trend & Forecast</h2>
            <Link to="/forecast" className="text-xs font-semibold text-[var(--accent)] hover:underline flex items-center gap-1">
              Details <ArrowRight className="h-3 w-3" />
            </Link>
          </div>
          <MonthlyForecastBarChart data={chartData} />
        </div>
      </div>

      {/* Alerts & Recurring */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="editorial-card p-6">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-bold">Recent Unusual Payments</h2>
            <Link to="/alerts" className="text-xs font-semibold text-[var(--accent)] hover:underline">
              Review all
            </Link>
          </div>
          {data.recent_anomalies.length === 0 ? (
            <p className="text-sm text-[var(--ink-muted)] py-4">No unusual payments flagged right now.</p>
          ) : (
            <div className="divide-y editorial-line">
              {data.recent_anomalies.map((tx) => (
                <div key={tx.id} className="py-3 flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold truncate">{tx.merchant_normalized}</span>
                      <AnomalyBadge reason={tx.anomaly_reason} />
                    </div>
                    <p className="text-xs text-[var(--ink-muted)] mt-0.5">{tx.anomaly_reason}</p>
                    <p className="text-[11px] opacity-60 mt-0.5">{formatShortDate(tx.tx_date)}</p>
                  </div>
                  <span className="font-bold tabular-nums whitespace-nowrap">
                    {formatINR(tx.amount)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="editorial-card p-6">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-bold flex items-center gap-2">
              <CalendarClock className="h-4 w-4 text-[var(--accent)]" />
              Detected Recurring Bills
            </h2>
            <Link to="/forecast" className="text-xs font-semibold text-[var(--accent)] hover:underline">
              See forecast
            </Link>
          </div>
          {data.upcoming_recurring.length === 0 ? (
            <p className="text-sm text-[var(--ink-muted)] py-4">Upload 2+ months of statements to auto-detect recurring bills & SIPs.</p>
          ) : (
            <div className="divide-y editorial-line">
              {data.upcoming_recurring.map((item, idx) => (
                <div key={idx} className="py-3 flex items-center justify-between gap-3">
                  <div>
                    <div className="font-semibold">{item.merchant}</div>
                    <div className="text-xs text-[var(--ink-muted)]">
                      {item.category_name} · Usually around day {item.typical_day}
                    </div>
                  </div>
                  <span className="font-bold tabular-nums">{formatINR(item.estimated_amount)}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
