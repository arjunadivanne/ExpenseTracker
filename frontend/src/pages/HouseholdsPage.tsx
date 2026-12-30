import { FormEvent, useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { Copy, RefreshCw, UserPlus, Users } from 'lucide-react'
import { apiRequest } from '../lib/api'
import { useScope } from '../contexts/ScopeContext'

interface MemberRow {
  user_id: string
  full_name: string
  role: 'owner' | 'member'
  is_me: boolean
}

export function HouseholdsPage() {
  const { households, setHouseholdId, refreshHouseholds } = useScope()
  const [newName, setNewName] = useState('')
  const [joinCode, setJoinCode] = useState('')
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [feedback, setFeedback] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const createMutation = useMutation({
    mutationFn: () =>
      apiRequest<{ id: string; name: string; invite_code: string }>('/api/households', {
        method: 'POST',
        body: JSON.stringify({ name: newName.trim() }),
      }),
    onSuccess: (res) => {
      setNewName('')
      setFeedback(`Created "${res.name}"! Share invite code: ${res.invite_code}`)
      setError(null)
      refreshHouseholds()
      setHouseholdId(res.id)
    },
    onError: (err) => setError(err instanceof Error ? err.message : 'Failed to create household.'),
  })

  const joinMutation = useMutation({
    mutationFn: () =>
      apiRequest<{ joined: boolean; household: { id: string; name?: string } }>('/api/households/join', {
        method: 'POST',
        body: JSON.stringify({ invite_code: joinCode.trim().toUpperCase() }),
      }),
    onSuccess: (res) => {
      setJoinCode('')
      setFeedback(`Joined "${res.household.name || 'Household'}"!`)
      setError(null)
      refreshHouseholds()
      if (res.household.id) setHouseholdId(res.household.id)
    },
    onError: (err) => setError(err instanceof Error ? err.message : 'Invalid invite code.'),
  })

  const regenMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest<{ invite_code: string }>(`/api/households/${id}/regenerate-code`, { method: 'POST' }),
    onSuccess: (res) => {
      setFeedback(`Invite code rotated to ${res.invite_code}`)
      refreshHouseholds()
    },
  })

  const { data: members = [] } = useQuery<MemberRow[]>({
    queryKey: ['household-members', selectedId],
    queryFn: () => apiRequest(`/api/households/${selectedId}/members`),
    enabled: Boolean(selectedId),
  })

  const handleCreate = (e: FormEvent) => {
    e.preventDefault()
    if (newName.trim()) createMutation.mutate()
  }

  const handleJoin = (e: FormEvent) => {
    e.preventDefault()
    if (joinCode.trim()) joinMutation.mutate()
  }

  return (
    <div className="space-y-6">
      <div className="border-b editorial-line pb-5">
        <h1 className="font-display text-3xl md:text-4xl tracking-tight text-[var(--accent)] uppercase">
          Family & Friends
        </h1>
        <p className="text-sm text-[var(--ink-muted)] mt-1">
          Keep personal spending private while sharing optional household or trip ledgers using an invite code.
        </p>
      </div>

      {feedback && <div className="border border-[var(--accent)]/40 bg-[var(--accent)]/10 px-4 py-3 text-sm">{feedback}</div>}
      {error && <div className="border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-700 dark:text-rose-300">{error}</div>}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <form onSubmit={handleCreate} className="editorial-card p-6 space-y-3">
          <h2 className="text-base font-bold flex items-center gap-2">
            <Users className="h-4 w-4 text-[var(--accent)]" />
            Create a Household / Group
          </h2>
          <input
            type="text"
            required
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="e.g., Family Home, Flatmates, Goa Trip"
            className="w-full px-3 py-2 text-sm editorial-input"
          />
          <button type="submit" disabled={createMutation.isPending} className="rounded-full px-5 py-2 text-sm font-semibold editorial-pill-solid">
            Create Group
          </button>
        </form>

        <form onSubmit={handleJoin} className="editorial-card p-6 space-y-3">
          <h2 className="text-base font-bold flex items-center gap-2">
            <UserPlus className="h-4 w-4 text-[var(--accent)]" />
            Join with Invite Code
          </h2>
          <input
            type="text"
            required
            value={joinCode}
            onChange={(e) => setJoinCode(e.target.value.toUpperCase())}
            placeholder="Enter 8-character code"
            className="w-full px-3 py-2 text-sm uppercase tracking-wider editorial-input"
          />
          <button type="submit" disabled={joinMutation.isPending} className="rounded-full px-5 py-2 text-sm font-semibold editorial-pill">
            Join Group
          </button>
        </form>
      </div>

      {/* My Households */}
      <div className="editorial-card p-6 space-y-4">
        <h2 className="text-base font-bold">Your Shared Spaces</h2>
        {households.length === 0 ? (
          <p className="text-sm text-[var(--ink-muted)]">You're not in any shared group yet. Create one above or enter an invite code.</p>
        ) : (
          <div className="divide-y editorial-line">
            {households.map((h) => (
              <div key={h.id} className="py-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="font-bold">{h.name}</div>
                    <div className="text-xs text-[var(--ink-muted)]">
                      Role: <span className="capitalize">{h.my_role}</span> · {h.member_count} member(s)
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <div className="inline-flex items-center gap-1.5 border editorial-line bg-[var(--bg)] px-3 py-1.5 text-xs font-mono font-semibold">
                      {h.invite_code}
                      <button
                        type="button"
                        onClick={() => {
                          void navigator.clipboard.writeText(h.invite_code)
                          setFeedback(`Copied invite code ${h.invite_code}`)
                        }}
                        className="text-[var(--ink-muted)] hover:text-[var(--ink)]"
                        title="Copy invite code"
                      >
                        <Copy className="h-3.5 w-3.5" />
                      </button>
                    </div>
                    {h.my_role === 'owner' && (
                      <button
                        type="button"
                        onClick={() => regenMutation.mutate(h.id)}
                        className="rounded-full border editorial-line p-1.5 text-[var(--ink-muted)] hover:text-[var(--ink)]"
                        title="Regenerate invite code"
                      >
                        <RefreshCw className="h-3.5 w-3.5" />
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => setSelectedId(selectedId === h.id ? null : h.id)}
                      className="rounded-full px-3 py-1.5 text-xs font-medium editorial-pill"
                    >
                      {selectedId === h.id ? 'Hide members' : 'Members'}
                    </button>
                    <button
                      type="button"
                      onClick={() => setHouseholdId(h.id)}
                      className="rounded-full px-3.5 py-1.5 text-xs font-semibold editorial-pill-solid"
                    >
                      Switch to Space
                    </button>
                  </div>
                </div>

                {selectedId === h.id && (
                  <div className="border editorial-line bg-[var(--bg)] p-3 space-y-1.5">
                    {members.map((m) => (
                      <div key={m.user_id} className="flex items-center justify-between text-xs">
                        <span>{m.full_name} {m.is_me ? '(you)' : ''}</span>
                        <span className="capitalize text-[var(--ink-muted)]">{m.role}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
