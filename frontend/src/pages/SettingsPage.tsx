import { FormEvent, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ShieldCheck, Trash2 } from 'lucide-react'
import { apiRequest, scopeQuery } from '../lib/api'
import { useScope } from '../contexts/ScopeContext'

interface RuleRow {
  id: string
  pattern: string
  match_type: string
  category_name: string
  category_color: string
  is_system: boolean
}

export function SettingsPage() {
  const { householdId, activeHousehold } = useScope()
  const queryClient = useQueryClient()
  const qs = scopeQuery(householdId)
  const [pattern, setPattern] = useState('')
  const [categoryId, setCategoryId] = useState('')

  const { data: health } = useQuery<{ ai_fallback_enabled: boolean; database_configured: boolean }>({
    queryKey: ['health'],
    queryFn: () => apiRequest('/api/health'),
  })

  const { data: rules = [] } = useQuery<RuleRow[]>({
    queryKey: ['rules', householdId],
    queryFn: () => apiRequest(`/api/rules${qs ? `?${qs}` : ''}`),
  })

  const { data: categories = [] } = useQuery<Array<{ id: string; name: string }>>({
    queryKey: ['categories', householdId],
    queryFn: () => apiRequest(`/api/categories${qs ? `?${qs}` : ''}`),
  })

  const createRuleMutation = useMutation({
    mutationFn: () =>
      apiRequest('/api/rules', {
        method: 'POST',
        body: JSON.stringify({
          pattern: pattern.trim(),
          match_type: pattern.includes('@') ? 'upi_handle' : 'contains',
          category_id: categoryId,
          household_id: householdId,
        }),
      }),
    onSuccess: () => {
      setPattern('')
      setCategoryId('')
      void queryClient.invalidateQueries({ queryKey: ['rules'] })
    },
  })

  const deleteRuleMutation = useMutation({
    mutationFn: (id: string) => apiRequest(`/api/rules/${id}`, { method: 'DELETE' }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['rules'] }),
  })

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    if (pattern.trim() && categoryId) createRuleMutation.mutate()
  }

  return (
    <div className="space-y-6">
      <div className="border-b editorial-line pb-5">
        <h1 className="font-display text-3xl md:text-4xl tracking-tight text-[var(--accent)] uppercase">
          Rules & Settings
        </h1>
        <p className="text-sm text-[var(--ink-muted)] mt-1">
          Managing rules for <strong>{activeHousehold ? activeHousehold.name : 'Personal Account'}</strong>
        </p>
      </div>

      {/* Privacy & AI Status */}
      <div className="editorial-card p-6 flex items-start gap-3">
        <ShieldCheck className="h-5 w-5 text-[var(--accent)] shrink-0 mt-0.5" />
        <div className="text-sm">
          <div className="font-bold">Categorization Engine Status</div>
          <p className="text-[var(--ink-muted)] mt-1">
            {health?.ai_fallback_enabled
              ? 'Optional Gemini AI fallback is ENABLED for unknown UPI merchants (only deduplicated merchant strings are sent—never account numbers or balances).'
              : 'Running 100% locally & free using rules + statistical models. Add GEMINI_API_KEY in backend/.env anytime to enable AI fallback for cryptic UPI names.'}
          </p>
        </div>
      </div>

      {/* Learned Merchant Rules */}
      <div className="editorial-card p-6 space-y-4">
        <h2 className="text-base font-bold">Your Merchant Rules</h2>
        <form onSubmit={handleSubmit} className="flex flex-wrap gap-2">
          <input
            type="text"
            required
            minLength={2}
            value={pattern}
            onChange={(e) => setPattern(e.target.value)}
            placeholder="Merchant keyword or UPI handle (e.g., kvraju@okaxis)"
            className="flex-1 min-w-[220px] px-3 py-2 text-sm editorial-input"
          />
          <select
            required
            value={categoryId}
            onChange={(e) => setCategoryId(e.target.value)}
            className="px-3 py-2 text-sm editorial-input"
          >
            <option value="">Select category...</option>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </select>
          <button type="submit" className="rounded-full px-5 py-2 text-sm font-semibold editorial-pill-solid">
            Add Rule
          </button>
        </form>

        <div className="divide-y editorial-line">
          {rules.length === 0 ? (
            <p className="text-sm text-[var(--ink-muted)] py-2">
              No custom rules yet. Edit a transaction's category to create one automatically.
            </p>
          ) : (
            rules.map((r) => (
              <div key={r.id} className="py-2.5 flex items-center justify-between text-sm">
                <div>
                  <span className="font-mono text-xs bg-[var(--bg)] border editorial-line px-2 py-0.5">{r.pattern}</span>
                  <span className="text-[var(--ink-muted)] mx-2">→</span>
                  <span className="font-semibold">{r.category_name}</span>
                  <span className="text-xs text-[var(--ink-muted)] ml-2">({r.match_type})</span>
                </div>
                <button
                  type="button"
                  onClick={() => deleteRuleMutation.mutate(r.id)}
                  className="text-[var(--ink-muted)] hover:text-[var(--accent)]"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  )
}
