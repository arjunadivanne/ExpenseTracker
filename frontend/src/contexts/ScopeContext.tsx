import React, { createContext, useContext, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { apiRequest } from '../lib/api'
import { useAuth } from './AuthContext'

export interface Household {
  id: string
  name: string
  invite_code: string
  my_role: 'owner' | 'member'
  member_count: number
}

interface ScopeContextValue {
  householdId: string | null
  activeHousehold: Household | null
  households: Household[]
  setHouseholdId: (id: string | null) => void
  refreshHouseholds: () => void
}

const ScopeContext = createContext<ScopeContextValue>({
  householdId: null,
  activeHousehold: null,
  households: [],
  setHouseholdId: () => {},
  refreshHouseholds: () => {},
})

export function ScopeProvider({ children }: { children: React.ReactNode }) {
  const { user } = useAuth()
  const [householdId, setHouseholdIdState] = useState<string | null>(() => {
    try {
      return localStorage.getItem('spendwise_active_household') || null
    } catch {
      return null
    }
  })

  const { data: households = [], refetch } = useQuery<Household[]>({
    queryKey: ['households', user?.id],
    queryFn: () => apiRequest<Household[]>('/api/households'),
    enabled: Boolean(user),
    retry: 1,
  })

  const setHouseholdId = (id: string | null) => {
    setHouseholdIdState(id)
    try {
      if (id) localStorage.setItem('spendwise_active_household', id)
      else localStorage.removeItem('spendwise_active_household')
    } catch {
      // ignore storage errors
    }
  }

  const activeHousehold = householdId ? households.find((h) => h.id === householdId) ?? null : null

  return (
    <ScopeContext.Provider
      value={{
        householdId: activeHousehold ? activeHousehold.id : null,
        activeHousehold,
        households,
        setHouseholdId,
        refreshHouseholds: () => void refetch(),
      }}
    >
      {children}
    </ScopeContext.Provider>
  )
}

export function useScope() {
  return useContext(ScopeContext)
}
