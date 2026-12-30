import { FormEvent, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ArrowLeft, Moon, Sun } from 'lucide-react'
import { apiRequest } from '../lib/api'
import { AppUser, useAuth } from '../contexts/AuthContext'
import { useTheme } from '../contexts/ThemeContext'

interface AuthResponse {
  access_token: string
  user: AppUser
}

export function AuthPage() {
  const { setSession } = useAuth()
  const { theme, toggleTheme } = useTheme()
  const [searchParams] = useSearchParams()
  const [mode, setMode] = useState<'login' | 'signup'>(
    searchParams.get('mode') === 'signup' ? 'signup' : 'login'
  )
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setLoading(true)
    setError(null)

    try {
      const endpoint = mode === 'signup' ? '/api/auth/register' : '/api/auth/login'
      const body =
        mode === 'signup'
          ? { full_name: fullName.trim(), email: email.trim(), password }
          : { email: email.trim(), password }
      const res = await apiRequest<AuthResponse>(endpoint, {
        method: 'POST',
        body: JSON.stringify(body),
      })
      setSession(res.access_token, res.user)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen flex flex-col bg-[var(--bg)] text-[var(--ink)]">
      <header className="border-b editorial-line px-5 md:px-10 h-14 flex items-center justify-between">
        <Link to="/" className="inline-flex items-center gap-2 text-sm font-medium hover:text-[var(--accent)]">
          <ArrowLeft className="h-4 w-4" />
          Back to SpendWise
        </Link>
        <button
          type="button"
          onClick={toggleTheme}
          aria-label="Toggle dark mode"
          className="rounded-full p-2 border editorial-line hover:bg-[var(--surface)] transition"
        >
          {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
        </button>
      </header>

      <div className="flex-1 flex items-center justify-center p-4">
        <div className="w-full max-w-md editorial-card p-8 md:p-10">
          <div className="font-display text-3xl tracking-tight text-[var(--accent)] mb-1">
            SPENDWISE
          </div>
          <p className="text-sm text-[var(--ink-muted)] mb-6">
            Smart tracker for UPI & bank statements
          </p>

          <div className="grid grid-cols-2 border editorial-line mb-6">
            <button
              type="button"
              onClick={() => { setMode('login'); setError(null) }}
              className={`py-2 text-sm font-semibold transition ${
                mode === 'login' ? 'bg-[var(--ink)] text-[var(--bg)]' : 'text-[var(--ink-muted)]'
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => { setMode('signup'); setError(null) }}
              className={`py-2 text-sm font-semibold transition ${
                mode === 'signup' ? 'bg-[var(--ink)] text-[var(--bg)]' : 'text-[var(--ink-muted)]'
              }`}
            >
              Create Account
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'signup' && (
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wide text-[var(--ink-muted)] mb-1.5">
                  Full name
                </label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="e.g., Lathika"
                  className="w-full px-3.5 py-2.5 text-sm editorial-input"
                />
              </div>
            )}
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-[var(--ink-muted)] mb-1.5">
                Email
              </label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full px-3.5 py-2.5 text-sm editorial-input"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-[var(--ink-muted)] mb-1.5">
                Password
              </label>
              <input
                type="password"
                required
                minLength={6}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="At least 6 characters"
                className="w-full px-3.5 py-2.5 text-sm editorial-input"
              />
            </div>

            {error && (
              <div className="border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-700 dark:text-rose-300">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-full py-3 text-sm font-semibold editorial-pill-solid disabled:opacity-60"
            >
              {loading ? 'Please wait...' : mode === 'signup' ? 'Create Account' : 'Sign In'}
            </button>
          </form>
        </div>
      </div>
    </div>
  )
}
