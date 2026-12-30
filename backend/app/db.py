"""Direct PostgreSQL connection helper using psycopg3 and DATABASE_URL."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

import psycopg
from psycopg.rows import dict_row

from app.config import Settings, get_settings

SCHEMA_SQL = """
create extension if not exists pgcrypto;

create table if not exists public.users (
  id uuid primary key default gen_random_uuid(),
  email text not null unique,
  password_hash text not null,
  full_name text not null default '',
  default_currency text not null default 'INR',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.households (
  id uuid primary key default gen_random_uuid(),
  name text not null check (char_length(trim(name)) between 1 and 80),
  created_by uuid not null references public.users (id) on delete cascade,
  invite_code text not null unique,
  created_at timestamptz not null default now()
);

create table if not exists public.household_members (
  household_id uuid not null references public.households (id) on delete cascade,
  user_id uuid not null references public.users (id) on delete cascade,
  role text not null default 'member' check (role in ('owner', 'member')),
  joined_at timestamptz not null default now(),
  primary key (household_id, user_id)
);

create table if not exists public.categories (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  slug text not null,
  icon text not null default 'tag',
  color text not null default '#64748b',
  kind text not null default 'expense' check (kind in ('expense', 'income', 'transfer')),
  is_system boolean not null default false,
  user_id uuid references public.users (id) on delete cascade,
  household_id uuid references public.households (id) on delete cascade,
  created_at timestamptz not null default now()
);

create unique index if not exists categories_system_slug_uidx
  on public.categories (slug) where is_system = true;

create table if not exists public.statements (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.users (id) on delete cascade,
  household_id uuid references public.households (id) on delete cascade,
  source_institution text not null default 'unknown',
  file_name text not null,
  file_hash text not null,
  file_type text not null check (file_type in ('csv', 'xlsx', 'xls', 'pdf')),
  row_count integer not null default 0,
  imported_count integer not null default 0,
  duplicate_count integer not null default 0,
  status text not null default 'imported' check (status in ('imported', 'failed')),
  period_start date,
  period_end date,
  error_message text,
  created_at timestamptz not null default now()
);

create table if not exists public.transactions (
  id uuid primary key default gen_random_uuid(),
  statement_id uuid references public.statements (id) on delete cascade,
  user_id uuid not null references public.users (id) on delete cascade,
  household_id uuid references public.households (id) on delete cascade,
  tx_date date not null,
  tx_time text,
  description_raw text not null,
  merchant_normalized text not null default 'Unknown',
  upi_handle text,
  reference_no text,
  amount numeric(14, 2) not null check (amount >= 0),
  direction text not null check (direction in ('debit', 'credit')),
  balance numeric(14, 2),
  category_id uuid references public.categories (id) on delete set null,
  categorization_source text not null default 'default',
  confidence real not null default 0,
  is_internal_transfer boolean not null default false,
  is_anomaly boolean not null default false,
  anomaly_score real not null default 0,
  anomaly_kind text,
  anomaly_reason text,
  user_dismissed_anomaly boolean not null default false,
  tx_fingerprint text not null,
  notes text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create unique index if not exists transactions_scope_fingerprint_uidx
  on public.transactions (
    coalesce(household_id, '00000000-0000-0000-0000-000000000000'::uuid),
    (case when household_id is null then user_id else '00000000-0000-0000-0000-000000000000'::uuid end),
    tx_fingerprint
  );

create index if not exists transactions_personal_date_idx
  on public.transactions (user_id, tx_date desc) where household_id is null;
create index if not exists transactions_household_date_idx
  on public.transactions (household_id, tx_date desc) where household_id is not null;

create table if not exists public.merchant_rules (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references public.users (id) on delete cascade,
  household_id uuid references public.households (id) on delete cascade,
  pattern text not null,
  match_type text not null default 'contains' check (match_type in ('contains', 'regex', 'upi_handle')),
  category_id uuid not null references public.categories (id) on delete cascade,
  clean_merchant_name text,
  priority integer not null default 100,
  is_system boolean not null default false,
  created_at timestamptz not null default now()
);

create table if not exists public.ai_merchant_cache (
  normalized_key text primary key,
  clean_merchant_name text not null,
  category_slug text not null,
  confidence real not null default 0.7,
  updated_at timestamptz not null default now()
);

create table if not exists public.monthly_budgets (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.users (id) on delete cascade,
  household_id uuid references public.households (id) on delete cascade,
  category_id uuid references public.categories (id) on delete cascade,
  month date not null,
  amount numeric(14, 2) not null check (amount > 0),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.forecasts (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.users (id) on delete cascade,
  household_id uuid references public.households (id) on delete cascade,
  target_month date not null,
  exclude_anomalies boolean not null default true,
  predicted_total numeric(14, 2) not null default 0,
  predicted_low numeric(14, 2) not null default 0,
  predicted_high numeric(14, 2) not null default 0,
  confidence_level text not null default 'low',
  recurring_total numeric(14, 2) not null default 0,
  variable_total numeric(14, 2) not null default 0,
  category_breakdown jsonb not null default '[]'::jsonb,
  recurring_items jsonb not null default '[]'::jsonb,
  methodology jsonb not null default '{}'::jsonb,
  computed_at timestamptz not null default now()
);
"""

SEED_CATEGORIES = [
    ("Food & Dining", "food", "utensils", "#f97316", "expense"),
    ("Groceries", "groceries", "shopping-basket", "#10b981", "expense"),
    ("Transport & Fuel", "transport", "car", "#3b82f6", "expense"),
    ("Bills & Utilities", "bills", "zap", "#eab308", "expense"),
    ("Shopping", "shopping", "shopping-bag", "#ec4899", "expense"),
    ("Subscriptions", "subscriptions", "repeat", "#8b5cf6", "expense"),
    ("Rent & Housing", "rent", "home", "#0f766e", "expense"),
    ("Health & Medical", "health", "heart-pulse", "#ef4444", "expense"),
    ("Education", "education", "graduation-cap", "#6366f1", "expense"),
    ("Entertainment", "entertainment", "film", "#a855f7", "expense"),
    ("Travel", "travel", "plane", "#06b6d4", "expense"),
    ("Investments & SIP", "investments", "trending-up", "#16a34a", "expense"),
    ("Family & Friends", "family", "users", "#14b8a6", "expense"),
    ("Cash & ATM", "cash", "banknote", "#78716c", "expense"),
    ("Personal Care", "personal-care", "sparkles", "#f43f5e", "expense"),
    ("Fees & Charges", "fees", "alert-circle", "#dc2626", "expense"),
    ("Income & Salary", "income", "wallet", "#22c55e", "income"),
    ("Refunds & Cashback", "refund", "rotate-ccw", "#0ea5e9", "income"),
    ("Self Transfer", "transfer", "arrow-left-right", "#94a3b8", "transfer"),
    ("Uncategorized", "uncategorized", "help-circle", "#64748b", "expense"),
]

SEED_RULES = [
    ("swiggy instamart", "contains", "groceries", "Swiggy Instamart", 220),
    ("swiggy", "contains", "food", "Swiggy", 200),
    ("zomato", "contains", "food", "Zomato", 200),
    ("dominos", "contains", "food", "Domino's", 190),
    ("chai point", "contains", "food", "Chai Point", 190),
    ("tiffins", "contains", "food", None, 130),
    ("blinkit", "contains", "groceries", "Blinkit", 210),
    ("zepto", "contains", "groceries", "Zepto", 210),
    ("bigbasket", "contains", "groceries", "BigBasket", 210),
    ("dmart", "contains", "groceries", "DMart", 210),
    ("uber", "contains", "transport", "Uber", 200),
    ("rapido", "contains", "transport", "Rapido", 200),
    ("ola", "contains", "transport", "Ola", 190),
    ("fastag", "contains", "transport", "FASTag", 200),
    ("indianoil", "contains", "transport", "IndianOil", 200),
    ("airtel", "contains", "bills", "Airtel", 200),
    ("jiofiber", "contains", "bills", "JioFiber", 210),
    ("bescom", "contains", "bills", "BESCOM Electricity", 210),
    ("amazon", "contains", "shopping", "Amazon", 200),
    ("flipkart", "contains", "shopping", "Flipkart", 200),
    ("myntra", "contains", "shopping", "Myntra", 200),
    ("ajio", "contains", "shopping", "AJIO", 200),
    ("netflix", "contains", "subscriptions", "Netflix", 220),
    ("spotify", "contains", "subscriptions", "Spotify", 220),
    ("hotstar", "contains", "subscriptions", "Disney+ Hotstar", 220),
    ("youtube premium", "contains", "subscriptions", "YouTube Premium", 225),
    ("nobroker", "contains", "rent", "NoBroker", 200),
    ("house rent", "contains", "rent", "House Rent", 200),
    ("apollo pharmacy", "contains", "health", "Apollo Pharmacy", 210),
    ("pharmeasy", "contains", "health", "PharmEasy", 210),
    ("bookmyshow", "contains", "entertainment", "BookMyShow", 210),
    ("pvr", "contains", "entertainment", "PVR Cinemas", 190),
    ("indigo", "contains", "travel", "IndiGo", 200),
    ("irctc", "contains", "travel", "IRCTC", 210),
    ("zerodha", "contains", "investments", "Zerodha", 210),
    ("groww", "contains", "investments", "Groww", 210),
    ("atm wdl", "contains", "cash", "ATM Withdrawal", 220),
    ("salary", "contains", "income", "Salary", 180),
    ("int.pd", "contains", "income", "Bank Interest", 200),
    ("cashback", "contains", "refund", "Cashback", 190),
    ("refund", "contains", "refund", "Refund", 180),
    ("self transfer", "contains", "transfer", "Self Transfer", 220),
]


@contextmanager
def get_conn(settings: Settings | None = None) -> Iterator[psycopg.Connection]:
    cfg = settings or get_settings()
    with psycopg.connect(cfg.database_url, row_factory=dict_row, prepare_threshold=None) as conn:
        yield conn


def init_db(settings: Settings | None = None) -> None:
    """Idempotently create tables and seed default categories & system merchant rules."""
    cfg = settings or get_settings()
    if not cfg.db_configured:
        return
    with get_conn(cfg) as conn:
        with conn.cursor() as cur:
            cur.execute(SCHEMA_SQL)
            for name, slug, icon, color, kind in SEED_CATEGORIES:
                cur.execute(
                    """
                    insert into public.categories (name, slug, icon, color, kind, is_system)
                    values (%s, %s, %s, %s, %s, true)
                    on conflict (slug) where is_system = true do nothing
                    """,
                    (name, slug, icon, color, kind),
                )
            cur.execute("select id, slug from public.categories where is_system = true")
            cat_map = {row["slug"]: row["id"] for row in cur.fetchall()}
            for pattern, match_type, slug, clean_name, priority in SEED_RULES:
                cid = cat_map.get(slug)
                if not cid:
                    continue
                cur.execute(
                    """
                    insert into public.merchant_rules (pattern, match_type, category_id, clean_merchant_name, priority, is_system)
                    select %s, %s, %s, %s, %s, true
                    where not exists (
                      select 1 from public.merchant_rules
                      where is_system = true and pattern = %s and match_type = %s
                    )
                    """,
                    (pattern, match_type, cid, clean_name, priority, pattern, match_type),
                )
        conn.commit()
