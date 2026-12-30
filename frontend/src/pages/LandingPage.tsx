import { Link } from 'react-router-dom'
import { ArrowRight, ArrowUpRight, Moon, Sun } from 'lucide-react'
import { useTheme } from '../contexts/ThemeContext'

const features = [
  {
    num: '01',
    title: 'Upload Any Statement',
    body: 'Drop CSV, Excel (.xlsx/.xls), or digital PDF statements from HDFC, SBI, ICICI, PhonePe, Paytm, and GPay. Overlapping dates are deduplicated automatically.',
  },
  {
    num: '02',
    title: 'Smart UPI Categorization',
    body: 'Parses cryptic UPI handles into clean merchants across 20 categories. Edit once and SpendWise remembers that merchant on every future upload.',
  },
  {
    num: '03',
    title: 'Unusual Payment Alerts',
    body: 'Flags category spikes, duplicate charges within 48 hours, recurring bill jumps over 15%, and first-time large payments—each with a plain-English reason.',
  },
  {
    num: '04',
    title: 'Next-Month Forecast',
    body: 'Separates fixed bills & SIPs from variable spending to predict next month’s total with a low–high confidence band.',
  },
  {
    num: '05',
    title: 'Friends & Family Spaces',
    body: 'Keep your personal spending private while sharing optional household, flatmate, or trip ledgers with a simple 8-character invite code.',
  },
  {
    num: '06',
    title: '100% Free & Private',
    body: 'Runs completely locally on rules and statistical models—no mandatory AI keys, no bank logins, and no credential sharing.',
  },
]

const steps = [
  { step: '1', title: 'Export Statement', detail: 'Download a CSV, Excel, or digital PDF from your bank or UPI app.' },
  { step: '2', title: 'Preview & Import', detail: 'Review detected merchants, duplicates, and categories before saving.' },
  { step: '3', title: 'Track & Forecast', detail: 'Catch unusual charges, set budgets, and share spaces with family.' },
]

export function LandingPage() {
  const { theme, toggleTheme } = useTheme()

  return (
    <div className="min-h-screen flex flex-col bg-[var(--bg)] text-[var(--ink)]">
      {/* Hairline Editorial Top Bar */}
      <header className="sticky top-0 z-20 bg-[var(--bg)]/95 backdrop-blur border-b editorial-line">
        <div className="max-w-[1440px] mx-auto flex items-center justify-between px-5 md:px-10 h-14">
          <nav className="flex items-center gap-6 md:gap-8 text-sm font-medium">
            <a href="#top" className="font-bold border-b-[3px] border-[var(--ink)] py-4">
              SpendWise
            </a>
            <a href="#features" className="hidden sm:inline opacity-80 hover:opacity-100 transition">
              Features
            </a>
            <a href="#how" className="hidden sm:inline opacity-80 hover:opacity-100 transition">
              How it works
            </a>
            <a href="#family" className="hidden md:inline opacity-80 hover:opacity-100 transition">
              Family
            </a>
          </nav>

          <div className="flex items-center gap-3 md:gap-4">
            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle dark mode"
              className="rounded-full p-2 border editorial-line hover:bg-[var(--surface)] transition"
            >
              {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>

            <Link
              to="/auth?mode=login"
              className="inline-flex items-center gap-1 rounded-full px-4 py-1.5 text-sm font-medium editorial-pill"
            >
              Sign in <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>

            <div className="hidden sm:block h-6 w-px bg-[var(--line)]" />

            <Link
              to="/auth?mode=signup"
              className="hidden sm:inline-flex text-sm font-semibold hover:text-[var(--accent)] transition"
            >
              Get started
            </Link>
          </div>
        </div>
      </header>

      {/* Hero Wordmark + Manifesto (mirrors Bravo editorial layout) */}
      <section id="top" className="max-w-[1440px] w-full mx-auto px-4 md:px-10 pt-8 md:pt-12 pb-16 md:pb-24">
        <div className="relative select-none overflow-hidden">
          <h1
            className="font-display uppercase tracking-[-0.045em] leading-[0.84] text-[var(--accent)] text-center"
            style={{ fontSize: 'clamp(3.6rem, 14.5vw, 14rem)' }}
          >
            SPENDWISE
          </h1>
          {/* Playful subtle accent mark inside wordmark vibe */}
          <span
            aria-hidden="true"
            className="hidden md:inline-flex absolute right-[6%] -bottom-1 items-center justify-center rounded-full bg-[var(--accent-bright)] text-[#23211e] font-display text-2xl h-14 w-14 shadow-sm rotate-12"
          >
            ₹
          </span>
        </div>

        <p
          className="mt-8 md:mt-12 font-semibold leading-[1.12] tracking-[-0.025em] text-[var(--accent)] max-w-5xl"
          style={{ fontSize: 'clamp(2rem, 4.6vw, 4.1rem)' }}
        >
          Hi there! We’re SpendWise, a “smart expense tracker” for UPI and bank statements — built for you, your friends, and your family.
        </p>

        <div className="mt-8 md:mt-10 flex flex-wrap items-center gap-4">
          <Link
            to="/auth?mode=signup"
            className="inline-flex items-center gap-2 rounded-full px-6 py-3 text-sm md:text-base font-semibold editorial-pill-solid"
          >
            Start tracking free <ArrowRight className="h-4 w-4" />
          </Link>
          <Link
            to="/auth?mode=login"
            className="inline-flex items-center gap-1.5 rounded-full px-6 py-3 text-sm md:text-base font-medium editorial-pill"
          >
            Sign in <ArrowUpRight className="h-4 w-4" />
          </Link>
          <span className="text-xs md:text-sm text-[var(--ink-muted)]">
            Supports HDFC · SBI · ICICI · PhonePe · Paytm · GPay
          </span>
        </div>
      </section>

      {/* Hairline Editorial Feature Grid */}
      <section id="features" className="border-t editorial-line">
        <div className="max-w-[1440px] mx-auto grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3">
          {features.map((f, idx) => (
            <div
              key={f.num}
              className={`p-7 md:p-9 border-b editorial-line ${
                idx % 3 !== 2 ? 'lg:border-r' : ''
              } ${idx % 2 === 0 ? 'md:border-r lg:border-r' : 'md:border-r-0'}`}
            >
              <div className="font-mono text-xs text-[var(--accent)] mb-4">{f.num}</div>
              <h2 className="text-xl font-bold tracking-tight mb-2.5">{f.title}</h2>
              <p className="text-sm leading-relaxed text-[var(--ink-muted)]">{f.body}</p>
            </div>
          ))}
        </div>
      </section>

      {/* How It Works */}
      <section id="how" className="max-w-[1440px] w-full mx-auto px-5 md:px-10 py-16 md:py-20">
        <h2 className="text-xs font-mono uppercase tracking-[0.18em] text-[var(--ink-muted)] mb-8">
          How it works
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
          {steps.map((s) => (
            <div key={s.step} className="border-t-2 border-[var(--ink)] pt-5">
              <div className="font-display text-4xl text-[var(--accent)] mb-3">{s.step}</div>
              <h3 className="text-lg font-bold mb-1.5">{s.title}</h3>
              <p className="text-sm text-[var(--ink-muted)] leading-relaxed">{s.detail}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Friends & Family CTA Strip */}
      <section id="family" className="border-t editorial-line">
        <div className="max-w-[1440px] mx-auto px-5 md:px-10 py-10 md:py-12 flex flex-wrap items-center justify-between gap-4">
          <Link
            to="/auth?mode=signup"
            className="text-2xl md:text-4xl font-bold tracking-tight hover:text-[var(--accent)] transition inline-flex items-center gap-3"
          >
            Personal or shared with family <ArrowRight className="h-7 w-7 md:h-9 md:w-9" />
          </Link>
          <span className="text-sm text-[var(--ink-muted)]">
            Private by default · Share via 8-char invite code
          </span>
        </div>
      </section>

      {/* Monumental Dark Footer (mirrors screenshot 2) */}
      <footer className="mt-auto bg-[#2D2B28] dark:bg-[#171614] text-[#E5E1CE] overflow-hidden">
        <div className="max-w-[1440px] mx-auto px-4 md:px-10 pt-10 md:pt-14 pb-8">
          <div className="relative select-none">
            <div
              className="font-display uppercase tracking-[-0.045em] leading-[0.84] text-[#E5E1CE] text-center"
              style={{ fontSize: 'clamp(3.6rem, 14.5vw, 14rem)' }}
            >
              SPENDWISE
            </div>
          </div>

          <div className="mt-10 pt-6 border-t border-[#E5E1CE]/20 flex flex-wrap items-center justify-between gap-4 text-xs text-[#E5E1CE]/70">
            <div>© 2026 SpendWise UPI · Smart Expense Tracker</div>
            <div className="flex items-center gap-5">
              <a href="#features" className="hover:text-[#E5E1CE]">Features</a>
              <a href="#how" className="hover:text-[#E5E1CE]">How it works</a>
              <Link to="/auth?mode=login" className="hover:text-[#E5E1CE]">Sign in</Link>
              <Link to="/auth?mode=signup" className="hover:text-[#E5E1CE]">Create account</Link>
            </div>
          </div>
        </div>
      </footer>
    </div>
  )
}
