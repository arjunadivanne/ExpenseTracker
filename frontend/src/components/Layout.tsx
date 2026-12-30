import { NavLink, Outlet } from 'react-router-dom'
import { ArrowUpRight, LogOut, Moon, Sun } from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import { useScope } from '../contexts/ScopeContext'
import { useTheme } from '../contexts/ThemeContext'
import { classNames } from '../lib/format'

const navItems = [
  { to: '/', label: 'Overview', end: true },
  { to: '/transactions', label: 'Ledger' },
  { to: '/alerts', label: 'Alerts' },
  { to: '/forecast', label: 'Forecast' },
  { to: '/households', label: 'Family' },
  { to: '/settings', label: 'Rules' },
]

export function Layout() {
  const { user, signOut } = useAuth()
  const { householdId, households, setHouseholdId } = useScope()
  const { theme, toggleTheme } = useTheme()

  return (
    <div className="min-h-screen flex flex-col bg-[var(--bg)] text-[var(--ink)]">
      {/* Hairline Editorial Top Bar (exact Bravo format) */}
      <header className="sticky top-0 z-20 bg-[var(--bg)]/95 backdrop-blur border-b editorial-line">
        <div className="max-w-[1440px] mx-auto flex items-center justify-between gap-4 px-4 md:px-10 h-14">
          <div className="flex items-center gap-6 md:gap-7 min-w-0">
            <NavLink to="/" className="font-display text-lg tracking-tight text-[var(--accent)] shrink-0">
              SPENDWISE
            </NavLink>

            <nav className="hidden lg:flex items-center gap-6 text-sm font-medium">
              {navItems.map(({ to, label, end }) => (
                <NavLink
                  key={to}
                  to={to}
                  end={end}
                  className={({ isActive }) =>
                    classNames(
                      'py-4 transition-colors border-b-[3px]',
                      isActive
                        ? 'border-[var(--ink)] font-bold text-[var(--ink)]'
                        : 'border-transparent text-[var(--ink-muted)] hover:text-[var(--ink)]'
                    )
                  }
                >
                  {label}
                </NavLink>
              ))}
            </nav>
          </div>

          <div className="flex items-center gap-2.5 md:gap-3.5 shrink-0">
            <select
              aria-label="Workspace scope"
              value={householdId || ''}
              onChange={(e) => setHouseholdId(e.target.value || null)}
              className="hidden sm:block rounded-full px-3 py-1 text-xs font-medium editorial-input"
            >
              <option value="">Personal</option>
              {households.map((h) => (
                <option key={h.id} value={h.id}>
                  {h.name} ({h.member_count})
                </option>
              ))}
            </select>

            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle dark mode"
              className="rounded-full p-1.5 border editorial-line hover:bg-[var(--surface)] transition"
            >
              {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>

            <NavLink
              to="/upload"
              className="inline-flex items-center gap-1 rounded-full px-3.5 py-1.5 text-xs md:text-sm font-medium editorial-pill"
            >
              Upload <ArrowUpRight className="h-3.5 w-3.5" />
            </NavLink>

            <div className="hidden md:block h-6 w-px bg-[var(--line)]" />

            <button
              type="button"
              onClick={() => void signOut()}
              title={`Sign out (${user?.email || ''})`}
              className="hidden md:inline-flex items-center gap-1.5 text-xs font-medium text-[var(--ink-muted)] hover:text-[var(--accent)] transition"
            >
              <LogOut className="h-3.5 w-3.5" />
              Sign out
            </button>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 w-full max-w-[1440px] mx-auto px-4 md:px-10 py-8 pb-24 lg:pb-12">
        <Outlet />
      </main>

      {/* Compact Editorial Dark Footer */}
      <footer className="hidden lg:block bg-[#2D2B28] dark:bg-[#171614] text-[#E5E1CE] mt-auto">
        <div className="max-w-[1440px] mx-auto px-10 py-6 flex items-center justify-between text-xs text-[#E5E1CE]/70">
          <span className="font-display text-sm tracking-tight text-[#E5E1CE]">SPENDWISE</span>
          <span>{user?.email}</span>
        </div>
      </footer>

      {/* Mobile Bottom Nav */}
      <nav className="lg:hidden fixed bottom-0 inset-x-0 z-20 flex justify-around border-t editorial-line bg-[var(--bg)] py-2 px-1">
        {navItems.slice(0, 5).map(({ to, label, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            className={({ isActive }) =>
              classNames(
                'text-[11px] font-medium px-2 py-1 rounded-full transition',
                isActive ? 'bg-[var(--ink)] text-[var(--bg)]' : 'text-[var(--ink-muted)]'
              )
            }
          >
            {label}
          </NavLink>
        ))}
      </nav>
    </div>
  )
}
