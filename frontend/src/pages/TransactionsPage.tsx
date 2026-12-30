import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, Search } from 'lucide-react'
import { apiRequest, downloadCsv, scopeQuery } from '../lib/api'
import { formatINR, formatShortDate } from '../lib/format'
import { useScope } from '../contexts/ScopeContext'
import { AnomalyBadge } from '../components/CategoryBadge'

interface Category {
  id: string
  name: string
  slug: string
  color: string
}

interface TransactionItem {
  id: string
  tx_date: string
  description_raw: string
  merchant_normalized: string
  upi_handle?: string | null
  amount: number
  direction: 'debit' | 'credit'
  category_id: string
  category_name: string
  category_color: string
  is_anomaly: boolean
  user_dismissed_anomaly: boolean
  anomaly_reason?: string | null
  is_internal_transfer: boolean
  member_name?: string
}

export function TransactionsPage() {
  const { householdId } = useScope()
  const queryClient = useQueryClient()
  const [search, setSearch] = useState('')
  const [categoryId, setCategoryId] = useState('')
  const [direction, setDirection] = useState('')
  const [anomaliesOnly, setAnomaliesOnly] = useState(false)
  const [saveRulePrompt, setSaveRulePrompt] = useState<{ tx: TransactionItem; nextCatId: string; nextCatName: string } | null>(null)

  const { data: categories = [] } = useQuery<Category[]>({
    queryKey: ['categories', householdId],
    queryFn: () => apiRequest<Category[]>(`/api/categories${householdId ? `?${scopeQuery(householdId)}` : ''}`),
  })

  const params = new URLSearchParams()
  if (householdId) params.set('household_id', householdId)
  if (search) params.set('search', search)
  if (categoryId) params.set('category_id', categoryId)
  if (direction) params.set('direction', direction)
  if (anomaliesOnly) params.set('anomalies_only', 'true')
  params.set('limit', '200')

  const { data, isLoading } = useQuery<{ total: number; items: TransactionItem[] }>({
    queryKey: ['transactions', householdId, search, categoryId, direction, anomaliesOnly],
    queryFn: () => apiRequest(`/api/transactions?${params.toString()}`),
  })

  const updateMutation = useMutation({
    mutationFn: ({ id, body }: { id: string; body: Record<string, unknown> }) =>
      apiRequest(`/api/transactions/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
    onSuccess: () => {
      setSaveRulePrompt(null)
      void queryClient.invalidateQueries({ queryKey: ['transactions'] })
      void queryClient.invalidateQueries({ queryKey: ['analytics-summary'] })
      void queryClient.invalidateQueries({ queryKey: ['alerts'] })
      void queryClient.invalidateQueries({ queryKey: ['forecast'] })
    },
  })

  const items = data?.items ?? []

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b editorial-line pb-5">
        <div>
          <h1 className="font-display text-3xl md:text-4xl tracking-tight text-[var(--accent)] uppercase">
            Ledger
          </h1>
          <p className="text-sm text-[var(--ink-muted)] mt-1">{data?.total ?? 0} total transaction(s)</p>
        </div>
        <button
          type="button"
          onClick={() => void downloadCsv(`/api/transactions/export?${params.toString()}`, 'transactions_export.csv')}
          className="inline-flex items-center gap-2 rounded-full px-4 py-2 text-sm font-medium editorial-pill"
        >
          <Download className="h-4 w-4" />
          Export CSV
        </button>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3 editorial-card p-4">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="h-4 w-4 text-[var(--ink-muted)] absolute left-3 top-2.5" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search merchant, UPI handle, narration..."
            className="w-full pl-9 pr-3 py-2 text-sm editorial-input"
          />
        </div>
        <select
          value={categoryId}
          onChange={(e) => setCategoryId(e.target.value)}
          className="px-3 py-2 text-sm editorial-input"
        >
          <option value="">All Categories</option>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>{c.name}</option>
          ))}
        </select>
        <select
          value={direction}
          onChange={(e) => setDirection(e.target.value)}
          className="px-3 py-2 text-sm editorial-input"
        >
          <option value="">Debit & Credit</option>
          <option value="debit">Expenses (Debit)</option>
          <option value="credit">Income (Credit)</option>
        </select>
        <label className="inline-flex items-center gap-2 text-sm cursor-pointer">
          <input
            type="checkbox"
            checked={anomaliesOnly}
            onChange={(e) => setAnomaliesOnly(e.target.checked)}
            className="accent-[var(--accent)]"
          />
          Flagged only
        </label>
      </div>

      {/* Save-rule banner */}
      {saveRulePrompt && (
        <div className="border border-[var(--accent)]/50 bg-[var(--accent)]/10 p-4 flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm">
            Always categorize <strong>{saveRulePrompt.tx.upi_handle || saveRulePrompt.tx.merchant_normalized}</strong> as{' '}
            <strong>{saveRulePrompt.nextCatName}</strong> on future uploads?
          </p>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => updateMutation.mutate({
                id: saveRulePrompt.tx.id,
                body: { category_id: saveRulePrompt.nextCatId, save_rule: false },
              })}
              className="rounded-full px-3.5 py-1.5 text-xs font-medium editorial-pill"
            >
              Just this one
            </button>
            <button
              type="button"
              onClick={() => updateMutation.mutate({
                id: saveRulePrompt.tx.id,
                body: { category_id: saveRulePrompt.nextCatId, save_rule: true },
              })}
              className="rounded-full px-3.5 py-1.5 text-xs font-semibold editorial-pill-solid"
            >
              Yes, always remember
            </button>
          </div>
        </div>
      )}

      {/* Table */}
      <div className="editorial-card overflow-hidden">
        {isLoading ? (
          <div className="p-10 text-center text-sm text-[var(--ink-muted)]">Loading transactions...</div>
        ) : items.length === 0 ? (
          <div className="p-10 text-center text-sm text-[var(--ink-muted)]">No transactions match your filters.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-[var(--bg)] text-xs uppercase text-[var(--ink-muted)] border-b editorial-line">
                <tr>
                  <th className="px-4 py-3">Date</th>
                  <th className="px-4 py-3">Merchant</th>
                  <th className="px-4 py-3">Category</th>
                  {householdId && <th className="px-4 py-3">Added By</th>}
                  <th className="px-4 py-3 text-right">Amount</th>
                </tr>
              </thead>
              <tbody className="divide-y editorial-line">
                {items.map((tx) => (
                  <tr key={tx.id} className="hover:bg-[var(--bg)]/60">
                    <td className="px-4 py-3 whitespace-nowrap text-xs text-[var(--ink-muted)]">{formatShortDate(tx.tx_date)}</td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold">{tx.merchant_normalized}</span>
                        {tx.is_anomaly && !tx.user_dismissed_anomaly && <AnomalyBadge reason={tx.anomaly_reason} />}
                        {tx.is_internal_transfer && (
                          <span className="rounded-full border editorial-line px-2 py-0.5 text-[10px] font-medium text-[var(--ink-muted)]">
                            Transfer
                          </span>
                        )}
                      </div>
                      <div className="text-[11px] text-[var(--ink-muted)] truncate max-w-md">{tx.upi_handle || tx.description_raw}</div>
                    </td>
                    <td className="px-4 py-3">
                      <select
                        value={tx.category_id || ''}
                        onChange={(e) => {
                          const nextCat = categories.find((c) => c.id === e.target.value)
                          if (nextCat) {
                            setSaveRulePrompt({ tx, nextCatId: nextCat.id, nextCatName: nextCat.name })
                          }
                        }}
                        className="px-2 py-1 text-xs font-medium editorial-input"
                      >
                        {categories.map((c) => (
                          <option key={c.id} value={c.id}>{c.name}</option>
                        ))}
                      </select>
                    </td>
                    {householdId && (
                      <td className="px-4 py-3 text-xs text-[var(--ink-muted)]">{tx.member_name || 'Member'}</td>
                    )}
                    <td className={`px-4 py-3 text-right font-bold tabular-nums whitespace-nowrap ${tx.direction === 'credit' ? 'text-[var(--accent)]' : ''}`}>
                      {tx.direction === 'credit' ? '+' : '-'}{formatINR(tx.amount)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
