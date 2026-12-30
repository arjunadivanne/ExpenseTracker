-- =============================================================================
-- Smart Expense Tracker — Initial Schema (Supabase Postgres + RLS)
-- =============================================================================
-- Run this entire script in the Supabase SQL Editor (or via supabase db push).
-- Security notes:
--   * All tables in `public` have RLS enabled.
--   * All policies target `TO authenticated` and wrap `auth.uid()` in a scalar
--     subquery `(select auth.uid())` for optimal query plan caching.
--   * All UPDATE policies specify both USING and WITH CHECK clauses.
--   * SECURITY DEFINER helpers use `set search_path = ''`, verify `auth.uid()`,
--     and revoke EXECUTE from PUBLIC / anon.
-- =============================================================================

create extension if not exists pgcrypto;

-- -----------------------------------------------------------------------------
-- 1. Core Tables
-- -----------------------------------------------------------------------------

create table if not exists public.profiles (
  id uuid primary key references auth.users (id) on delete cascade,
  full_name text not null default '',
  avatar_url text,
  default_currency text not null default 'INR' check (char_length(default_currency) = 3),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.households (
  id uuid primary key default gen_random_uuid(),
  name text not null check (char_length(trim(name)) between 1 and 80),
  created_by uuid not null references auth.users (id) on delete cascade,
  invite_code text not null unique check (invite_code ~ '^[A-Z0-9]{6,12}$'),
  created_at timestamptz not null default now()
);

create table if not exists public.household_members (
  household_id uuid not null references public.households (id) on delete cascade,
  user_id uuid not null references auth.users (id) on delete cascade,
  role text not null default 'member' check (role in ('owner', 'member')),
  joined_at timestamptz not null default now(),
  primary key (household_id, user_id)
);

create table if not exists public.categories (
  id uuid primary key default gen_random_uuid(),
  name text not null check (char_length(trim(name)) between 1 and 60),
  slug text not null check (slug ~ '^[a-z0-9_-]+$'),
  icon text not null default 'tag',
  color text not null default '#64748b',
  kind text not null default 'expense' check (kind in ('expense', 'income', 'transfer')),
  is_system boolean not null default false,
  user_id uuid references auth.users (id) on delete cascade,
  household_id uuid references public.households (id) on delete cascade,
  created_at timestamptz not null default now(),
  constraint categories_scope_check check (
    (is_system = true and user_id is null and household_id is null)
    or (is_system = false and (user_id is not null or household_id is not null))
  )
);

create unique index if not exists categories_system_slug_uidx
  on public.categories (slug)
  where is_system = true;

create unique index if not exists categories_personal_slug_uidx
  on public.categories (user_id, slug)
  where is_system = false and household_id is null;

create unique index if not exists categories_household_slug_uidx
  on public.categories (household_id, slug)
  where is_system = false and household_id is not null;

create table if not exists public.statements (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  household_id uuid references public.households (id) on delete cascade,
  source_institution text not null default 'unknown',
  file_name text not null,
  file_hash text not null,
  file_type text not null check (file_type in ('csv', 'xlsx', 'xls', 'pdf')),
  storage_path text,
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
  user_id uuid not null references auth.users (id) on delete cascade,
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
  categorization_source text not null default 'default'
    check (categorization_source in ('user_override', 'user_rule', 'system_rule', 'ai_cache', 'ai', 'default')),
  confidence real not null default 0 check (confidence >= 0 and confidence <= 1),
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

-- Scope-aware deduplication index
create unique index if not exists transactions_scope_fingerprint_uidx
  on public.transactions (
    coalesce(household_id, '00000000-0000-0000-0000-000000000000'::uuid),
    (case when household_id is null then user_id else '00000000-0000-0000-0000-000000000000'::uuid end),
    tx_fingerprint
  );

create table if not exists public.merchant_rules (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references auth.users (id) on delete cascade,
  household_id uuid references public.households (id) on delete cascade,
  pattern text not null check (char_length(trim(pattern)) >= 2),
  match_type text not null default 'contains' check (match_type in ('contains', 'regex', 'upi_handle')),
  category_id uuid not null references public.categories (id) on delete cascade,
  clean_merchant_name text,
  priority integer not null default 100,
  is_system boolean not null default false,
  created_at timestamptz not null default now(),
  constraint merchant_rules_scope_check check (
    (is_system = true and user_id is null and household_id is null)
    or (is_system = false and (user_id is not null or household_id is not null))
  )
);

-- Shared non-PII cache for optional Gemini fallback responses
create table if not exists public.ai_merchant_cache (
  normalized_key text primary key,
  clean_merchant_name text not null,
  category_slug text not null,
  confidence real not null default 0.7 check (confidence >= 0 and confidence <= 1),
  updated_at timestamptz not null default now()
);

create table if not exists public.monthly_budgets (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  household_id uuid references public.households (id) on delete cascade,
  category_id uuid references public.categories (id) on delete cascade,
  month date not null check (extract(day from month) = 1),
  amount numeric(14, 2) not null check (amount > 0),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create unique index if not exists monthly_budgets_scope_uidx
  on public.monthly_budgets (
    coalesce(household_id, '00000000-0000-0000-0000-000000000000'::uuid),
    (case when household_id is null then user_id else '00000000-0000-0000-0000-000000000000'::uuid end),
    coalesce(category_id, '00000000-0000-0000-0000-000000000000'::uuid),
    month
  );

create table if not exists public.forecasts (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  household_id uuid references public.households (id) on delete cascade,
  target_month date not null check (extract(day from target_month) = 1),
  exclude_anomalies boolean not null default true,
  predicted_total numeric(14, 2) not null default 0,
  predicted_low numeric(14, 2) not null default 0,
  predicted_high numeric(14, 2) not null default 0,
  confidence_level text not null default 'low' check (confidence_level in ('low', 'medium', 'high')),
  recurring_total numeric(14, 2) not null default 0,
  variable_total numeric(14, 2) not null default 0,
  category_breakdown jsonb not null default '[]'::jsonb,
  recurring_items jsonb not null default '[]'::jsonb,
  methodology jsonb not null default '{}'::jsonb,
  computed_at timestamptz not null default now()
);

create unique index if not exists forecasts_scope_uidx
  on public.forecasts (
    coalesce(household_id, '00000000-0000-0000-0000-000000000000'::uuid),
    (case when household_id is null then user_id else '00000000-0000-0000-0000-000000000000'::uuid end),
    target_month,
    exclude_anomalies
  );

-- -----------------------------------------------------------------------------
-- 2. Performance Indexes
-- -----------------------------------------------------------------------------

create index if not exists household_members_user_idx on public.household_members (user_id);
create index if not exists statements_user_date_idx on public.statements (user_id, created_at desc);
create index if not exists statements_household_date_idx on public.statements (household_id, created_at desc) where household_id is not null;

create index if not exists transactions_personal_date_idx
  on public.transactions (user_id, tx_date desc)
  where household_id is null;
create index if not exists transactions_household_date_idx
  on public.transactions (household_id, tx_date desc)
  where household_id is not null;
create index if not exists transactions_statement_idx on public.transactions (statement_id);
create index if not exists transactions_category_idx on public.transactions (category_id);
create index if not exists transactions_anomaly_idx
  on public.transactions (user_id, household_id, tx_date desc)
  where is_anomaly = true and user_dismissed_anomaly = false;

create index if not exists merchant_rules_user_idx on public.merchant_rules (user_id) where user_id is not null;
create index if not exists merchant_rules_household_idx on public.merchant_rules (household_id) where household_id is not null;
create index if not exists merchant_rules_system_idx on public.merchant_rules (priority desc) where is_system = true;

-- -----------------------------------------------------------------------------
-- 3. Triggers & Helper Functions
-- -----------------------------------------------------------------------------

create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

drop trigger if exists profiles_set_updated_at on public.profiles;
create trigger profiles_set_updated_at
  before update on public.profiles
  for each row execute function public.set_updated_at();

drop trigger if exists transactions_set_updated_at on public.transactions;
create trigger transactions_set_updated_at
  before update on public.transactions
  for each row execute function public.set_updated_at();

drop trigger if exists monthly_budgets_set_updated_at on public.monthly_budgets;
create trigger monthly_budgets_set_updated_at
  before update on public.monthly_budgets
  for each row execute function public.set_updated_at();

-- Auto-create profile when a user signs up via Supabase Auth
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  insert into public.profiles (id, full_name)
  values (
    new.id,
    coalesce(nullif(trim(new.raw_user_meta_data ->> 'full_name'), ''), split_part(coalesce(new.email, ''), '@', 1))
  )
  on conflict (id) do nothing;
  return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

-- Membership helpers (SECURITY DEFINER avoids recursive RLS on household_members)
create or replace function public.is_household_member(p_household_id uuid)
returns boolean
language sql
security definer
set search_path = ''
stable
as $$
  select (select auth.uid()) is not null and exists (
    select 1
    from public.household_members hm
    where hm.household_id = p_household_id
      and hm.user_id = (select auth.uid())
  );
$$;

create or replace function public.is_household_owner(p_household_id uuid)
returns boolean
language sql
security definer
set search_path = ''
stable
as $$
  select (select auth.uid()) is not null and exists (
    select 1
    from public.household_members hm
    where hm.household_id = p_household_id
      and hm.user_id = (select auth.uid())
      and hm.role = 'owner'
  );
$$;

revoke all on function public.is_household_member(uuid) from public, anon;
grant execute on function public.is_household_member(uuid) to authenticated;

revoke all on function public.is_household_owner(uuid) from public, anon;
grant execute on function public.is_household_owner(uuid) to authenticated;

-- Create a household and automatically add creator as owner
create or replace function public.create_household(p_name text)
returns public.households
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid uuid := (select auth.uid());
  v_code text;
  v_row public.households;
begin
  if v_uid is null then
    raise exception 'Authentication required';
  end if;

  if char_length(trim(coalesce(p_name, ''))) = 0 then
    raise exception 'Household name is required';
  end if;

  -- Generate a readable 8-char uppercase invite code without ambiguous chars
  v_code := upper(substr(replace(replace(encode(extensions.gen_random_bytes(8), 'base64'), '+', ''), '/', ''), 1, 8));
  v_code := regexp_replace(v_code, '[^A-Z0-9]', 'X', 'g');

  insert into public.households (name, created_by, invite_code)
  values (trim(p_name), v_uid, v_code)
  returning * into v_row;

  insert into public.household_members (household_id, user_id, role)
  values (v_row.id, v_uid, 'owner');

  return v_row;
end;
$$;

revoke all on function public.create_household(text) from public, anon;
grant execute on function public.create_household(text) to authenticated;

-- Join a household using an invite code
create or replace function public.join_household_by_code(p_code text)
returns uuid
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid uuid := (select auth.uid());
  v_household_id uuid;
begin
  if v_uid is null then
    raise exception 'Authentication required';
  end if;

  select id into v_household_id
  from public.households
  where upper(invite_code) = upper(trim(coalesce(p_code, '')));

  if v_household_id is null then
    raise exception 'Invalid invite code';
  end if;

  insert into public.household_members (household_id, user_id, role)
  values (v_household_id, v_uid, 'member')
  on conflict (household_id, user_id) do nothing;

  return v_household_id;
end;
$$;

revoke all on function public.join_household_by_code(text) from public, anon;
grant execute on function public.join_household_by_code(text) to authenticated;

-- Rotate invite code (owner only)
create or replace function public.regenerate_household_invite_code(p_household_id uuid)
returns text
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_code text;
begin
  if not public.is_household_owner(p_household_id) then
    raise exception 'Only the household owner can regenerate the invite code';
  end if;

  v_code := upper(substr(replace(replace(encode(extensions.gen_random_bytes(8), 'base64'), '+', ''), '/', ''), 1, 8));
  v_code := regexp_replace(v_code, '[^A-Z0-9]', 'X', 'g');

  update public.households
  set invite_code = v_code
  where id = p_household_id;

  return v_code;
end;
$$;

revoke all on function public.regenerate_household_invite_code(uuid) from public, anon;
grant execute on function public.regenerate_household_invite_code(uuid) to authenticated;

-- -----------------------------------------------------------------------------
-- 4. Row Level Security & Policies
-- -----------------------------------------------------------------------------

alter table public.profiles enable row level security;
alter table public.households enable row level security;
alter table public.household_members enable row level security;
alter table public.categories enable row level security;
alter table public.statements enable row level security;
alter table public.transactions enable row level security;
alter table public.merchant_rules enable row level security;
alter table public.ai_merchant_cache enable row level security;
alter table public.monthly_budgets enable row level security;
alter table public.forecasts enable row level security;

-- Explicit table grants (RLS enforces row visibility)
grant select, insert, update, delete on
  public.profiles,
  public.households,
  public.household_members,
  public.categories,
  public.statements,
  public.transactions,
  public.merchant_rules,
  public.ai_merchant_cache,
  public.monthly_budgets,
  public.forecasts
to authenticated;

-- profiles: users see their own profile and profiles of fellow household members
create policy "profiles_select_self_or_household" on public.profiles
  for select to authenticated
  using (
    id = (select auth.uid())
    or exists (
      select 1
      from public.household_members hm1
      join public.household_members hm2 on hm1.household_id = hm2.household_id
      where hm1.user_id = (select auth.uid())
        and hm2.user_id = public.profiles.id
    )
  );

create policy "profiles_insert_self" on public.profiles
  for insert to authenticated
  with check (id = (select auth.uid()));

create policy "profiles_update_self" on public.profiles
  for update to authenticated
  using (id = (select auth.uid()))
  with check (id = (select auth.uid()));

-- households
create policy "households_select_members" on public.households
  for select to authenticated
  using (public.is_household_member(id));

create policy "households_insert_creator" on public.households
  for insert to authenticated
  with check (created_by = (select auth.uid()));

create policy "households_update_owner" on public.households
  for update to authenticated
  using (public.is_household_owner(id))
  with check (public.is_household_owner(id));

create policy "households_delete_owner" on public.households
  for delete to authenticated
  using (public.is_household_owner(id));

-- household_members
create policy "household_members_select_members" on public.household_members
  for select to authenticated
  using (public.is_household_member(household_id));

create policy "household_members_delete_self_or_owner" on public.household_members
  for delete to authenticated
  using (user_id = (select auth.uid()) or public.is_household_owner(household_id));

-- categories: system categories are read-only to all authenticated users
create policy "categories_select_scoped" on public.categories
  for select to authenticated
  using (
    is_system = true
    or (household_id is null and user_id = (select auth.uid()))
    or (household_id is not null and public.is_household_member(household_id))
  );

create policy "categories_insert_scoped" on public.categories
  for insert to authenticated
  with check (
    is_system = false
    and (
      (household_id is null and user_id = (select auth.uid()))
      or (household_id is not null and public.is_household_member(household_id))
    )
  );

create policy "categories_update_scoped" on public.categories
  for update to authenticated
  using (
    is_system = false
    and (
      (household_id is null and user_id = (select auth.uid()))
      or (household_id is not null and public.is_household_member(household_id))
    )
  )
  with check (
    is_system = false
    and (
      (household_id is null and user_id = (select auth.uid()))
      or (household_id is not null and public.is_household_member(household_id))
    )
  );

create policy "categories_delete_scoped" on public.categories
  for delete to authenticated
  using (
    is_system = false
    and (
      (household_id is null and user_id = (select auth.uid()))
      or (household_id is not null and public.is_household_member(household_id))
    )
  );

-- statements
create policy "statements_select_scoped" on public.statements
  for select to authenticated
  using (
    (household_id is null and user_id = (select auth.uid()))
    or (household_id is not null and public.is_household_member(household_id))
  );

create policy "statements_insert_scoped" on public.statements
  for insert to authenticated
  with check (
    user_id = (select auth.uid())
    and (household_id is null or public.is_household_member(household_id))
  );

create policy "statements_delete_scoped" on public.statements
  for delete to authenticated
  using (
    (household_id is null and user_id = (select auth.uid()))
    or (household_id is not null and (user_id = (select auth.uid()) or public.is_household_owner(household_id)))
  );

-- transactions
create policy "transactions_select_scoped" on public.transactions
  for select to authenticated
  using (
    (household_id is null and user_id = (select auth.uid()))
    or (household_id is not null and public.is_household_member(household_id))
  );

create policy "transactions_insert_scoped" on public.transactions
  for insert to authenticated
  with check (
    user_id = (select auth.uid())
    and (household_id is null or public.is_household_member(household_id))
  );

create policy "transactions_update_scoped" on public.transactions
  for update to authenticated
  using (
    (household_id is null and user_id = (select auth.uid()))
    or (household_id is not null and public.is_household_member(household_id))
  )
  with check (
    (household_id is null and user_id = (select auth.uid()))
    or (household_id is not null and public.is_household_member(household_id))
  );

create policy "transactions_delete_scoped" on public.transactions
  for delete to authenticated
  using (
    (household_id is null and user_id = (select auth.uid()))
    or (household_id is not null and (user_id = (select auth.uid()) or public.is_household_owner(household_id)))
  );

-- merchant_rules
create policy "merchant_rules_select_scoped" on public.merchant_rules
  for select to authenticated
  using (
    is_system = true
    or (household_id is null and user_id = (select auth.uid()))
    or (household_id is not null and public.is_household_member(household_id))
  );

create policy "merchant_rules_insert_scoped" on public.merchant_rules
  for insert to authenticated
  with check (
    is_system = false
    and (
      (household_id is null and user_id = (select auth.uid()))
      or (household_id is not null and public.is_household_member(household_id))
    )
  );

create policy "merchant_rules_update_scoped" on public.merchant_rules
  for update to authenticated
  using (
    is_system = false
    and (
      (household_id is null and user_id = (select auth.uid()))
      or (household_id is not null and public.is_household_member(household_id))
    )
  )
  with check (
    is_system = false
    and (
      (household_id is null and user_id = (select auth.uid()))
      or (household_id is not null and public.is_household_member(household_id))
    )
  );

create policy "merchant_rules_delete_scoped" on public.merchant_rules
  for delete to authenticated
  using (
    is_system = false
    and (
      (household_id is null and user_id = (select auth.uid()))
      or (household_id is not null and public.is_household_member(household_id))
    )
  );

-- ai_merchant_cache (non-PII shared merchant lookup cache)
create policy "ai_cache_select_authenticated" on public.ai_merchant_cache
  for select to authenticated
  using (true);

create policy "ai_cache_insert_authenticated" on public.ai_merchant_cache
  for insert to authenticated
  with check (char_length(normalized_key) >= 2);

create policy "ai_cache_update_authenticated" on public.ai_merchant_cache
  for update to authenticated
  using (true)
  with check (char_length(normalized_key) >= 2);

-- monthly_budgets
create policy "budgets_select_scoped" on public.monthly_budgets
  for select to authenticated
  using (
    (household_id is null and user_id = (select auth.uid()))
    or (household_id is not null and public.is_household_member(household_id))
  );

create policy "budgets_insert_scoped" on public.monthly_budgets
  for insert to authenticated
  with check (
    user_id = (select auth.uid())
    and (household_id is null or public.is_household_member(household_id))
  );

create policy "budgets_update_scoped" on public.monthly_budgets
  for update to authenticated
  using (
    (household_id is null and user_id = (select auth.uid()))
    or (household_id is not null and public.is_household_member(household_id))
  )
  with check (
    (household_id is null and user_id = (select auth.uid()))
    or (household_id is not null and public.is_household_member(household_id))
  );

create policy "budgets_delete_scoped" on public.monthly_budgets
  for delete to authenticated
  using (
    (household_id is null and user_id = (select auth.uid()))
    or (household_id is not null and public.is_household_member(household_id))
  );

-- forecasts
create policy "forecasts_select_scoped" on public.forecasts
  for select to authenticated
  using (
    (household_id is null and user_id = (select auth.uid()))
    or (household_id is not null and public.is_household_member(household_id))
  );

create policy "forecasts_insert_scoped" on public.forecasts
  for insert to authenticated
  with check (
    user_id = (select auth.uid())
    and (household_id is null or public.is_household_member(household_id))
  );

create policy "forecasts_update_scoped" on public.forecasts
  for update to authenticated
  using (
    (household_id is null and user_id = (select auth.uid()))
    or (household_id is not null and public.is_household_member(household_id))
  )
  with check (
    (household_id is null and user_id = (select auth.uid()))
    or (household_id is not null and public.is_household_member(household_id))
  );

-- -----------------------------------------------------------------------------
-- 5. Seed Default System Categories
-- -----------------------------------------------------------------------------

insert into public.categories (name, slug, icon, color, kind, is_system) values
  ('Food & Dining', 'food', 'utensils', '#f97316', 'expense', true),
  ('Groceries', 'groceries', 'shopping-basket', '#10b981', 'expense', true),
  ('Transport & Fuel', 'transport', 'car', '#3b82f6', 'expense', true),
  ('Bills & Utilities', 'bills', 'zap', '#eab308', 'expense', true),
  ('Shopping', 'shopping', 'shopping-bag', '#ec4899', 'expense', true),
  ('Subscriptions', 'subscriptions', 'repeat', '#8b5cf6', 'expense', true),
  ('Rent & Housing', 'rent', 'home', '#0f766e', 'expense', true),
  ('Health & Medical', 'health', 'heart-pulse', '#ef4444', 'expense', true),
  ('Education', 'education', 'graduation-cap', '#6366f1', 'expense', true),
  ('Entertainment', 'entertainment', 'film', '#a855f7', 'expense', true),
  ('Travel', 'travel', 'plane', '#06b6d4', 'expense', true),
  ('Investments & SIP', 'investments', 'trending-up', '#16a34a', 'expense', true),
  ('Family & Friends', 'family', 'users', '#14b8a6', 'expense', true),
  ('Cash & ATM', 'cash', 'banknote', '#78716c', 'expense', true),
  ('Personal Care', 'personal-care', 'sparkles', '#f43f5e', 'expense', true),
  ('Fees & Charges', 'fees', 'alert-circle', '#dc2626', 'expense', true),
  ('Income & Salary', 'income', 'wallet', '#22c55e', 'income', true),
  ('Refunds & Cashback', 'refund', 'rotate-ccw', '#0ea5e9', 'income', true),
  ('Self Transfer', 'transfer', 'arrow-left-right', '#94a3b8', 'transfer', true),
  ('Uncategorized', 'uncategorized', 'help-circle', '#64748b', 'expense', true)
on conflict (slug) where is_system = true do nothing;

-- -----------------------------------------------------------------------------
-- 6. Seed Starter Indian Merchant Rules (System)
-- -----------------------------------------------------------------------------

with cat as (select id, slug from public.categories where is_system = true)
insert into public.merchant_rules (pattern, match_type, category_id, clean_merchant_name, priority, is_system)
select v.pattern, v.match_type, c.id, v.clean_name, v.priority, true
from (values
  -- Food & Dining
  ('swiggy', 'contains', 'food', 'Swiggy', 200),
  ('zomato', 'contains', 'food', 'Zomato', 200),
  ('dominos', 'contains', 'food', 'Domino''s', 190),
  ('pizza hut', 'contains', 'food', 'Pizza Hut', 190),
  ('mcdonald', 'contains', 'food', 'McDonald''s', 190),
  ('starbucks', 'contains', 'food', 'Starbucks', 190),
  ('chai point', 'contains', 'food', 'Chai Point', 190),
  ('cafe coffee', 'contains', 'food', 'Cafe Coffee Day', 190),
  ('kfc', 'contains', 'food', 'KFC', 180),
  ('burger king', 'contains', 'food', 'Burger King', 180),
  ('restaurant', 'contains', 'food', null, 120),
  ('bakery', 'contains', 'food', null, 120),
  -- Groceries
  ('blinkit', 'contains', 'groceries', 'Blinkit', 210),
  ('zepto', 'contains', 'groceries', 'Zepto', 210),
  ('instamart', 'contains', 'groceries', 'Swiggy Instamart', 220),
  ('bigbasket', 'contains', 'groceries', 'BigBasket', 210),
  ('dmart', 'contains', 'groceries', 'DMart', 210),
  ('reliance fresh', 'contains', 'groceries', 'Reliance Fresh', 200),
  ('reliance smart', 'contains', 'groceries', 'Reliance Smart', 200),
  ('jiomart', 'contains', 'groceries', 'JioMart', 200),
  ('more supermarket', 'contains', 'groceries', 'More Supermarket', 200),
  -- Transport & Fuel
  ('uber', 'contains', 'transport', 'Uber', 200),
  ('ola cabs', 'contains', 'transport', 'Ola', 200),
  ('ani technologies', 'contains', 'transport', 'Ola', 200),
  ('rapido', 'contains', 'transport', 'Rapido', 200),
  ('namma yatri', 'contains', 'transport', 'Namma Yatri', 200),
  ('fastag', 'contains', 'transport', 'FASTag', 200),
  ('indianoil', 'contains', 'transport', 'IndianOil', 200),
  ('hpcl', 'contains', 'transport', 'HPCL Fuel', 190),
  ('bpcl', 'contains', 'transport', 'BPCL Fuel', 190),
  ('shell petrol', 'contains', 'transport', 'Shell', 200),
  ('metro rail', 'contains', 'transport', 'Metro', 190),
  ('dmrc', 'contains', 'transport', 'Delhi Metro', 190),
  ('bmrcl', 'contains', 'transport', 'Namma Metro', 190),
  ('petrol', 'contains', 'transport', null, 130),
  -- Bills & Utilities
  ('airtel', 'contains', 'bills', 'Airtel', 200),
  ('jiofiber', 'contains', 'bills', 'JioFiber', 210),
  ('reliance jio', 'contains', 'bills', 'Jio', 200),
  ('vodafone', 'contains', 'bills', 'Vi', 190),
  ('act fibernet', 'contains', 'bills', 'ACT Fibernet', 210),
  ('bescom', 'contains', 'bills', 'BESCOM Electricity', 210),
  ('tata power', 'contains', 'bills', 'Tata Power', 210),
  ('adani electricity', 'contains', 'bills', 'Adani Electricity', 210),
  ('mahanagar gas', 'contains', 'bills', 'Mahanagar Gas', 210),
  ('indane', 'contains', 'bills', 'Indane Gas', 190),
  ('bharat gas', 'contains', 'bills', 'Bharat Gas', 190),
  ('electricity', 'contains', 'bills', null, 140),
  ('broadband', 'contains', 'bills', null, 140),
  -- Shopping
  ('amazon', 'contains', 'shopping', 'Amazon', 200),
  ('flipkart', 'contains', 'shopping', 'Flipkart', 200),
  ('myntra', 'contains', 'shopping', 'Myntra', 200),
  ('ajio', 'contains', 'shopping', 'AJIO', 200),
  ('meesho', 'contains', 'shopping', 'Meesho', 200),
  ('nykaa', 'contains', 'shopping', 'Nykaa', 200),
  ('croma', 'contains', 'shopping', 'Croma', 190),
  ('decathlon', 'contains', 'shopping', 'Decathlon', 190),
  -- Subscriptions
  ('netflix', 'contains', 'subscriptions', 'Netflix', 220),
  ('spotify', 'contains', 'subscriptions', 'Spotify', 220),
  ('hotstar', 'contains', 'subscriptions', 'Disney+ Hotstar', 220),
  ('amazon prime', 'contains', 'subscriptions', 'Amazon Prime', 225),
  ('youtube premium', 'contains', 'subscriptions', 'YouTube Premium', 225),
  ('google one', 'contains', 'subscriptions', 'Google One', 220),
  ('apple.com/bill', 'contains', 'subscriptions', 'Apple Services', 220),
  ('icloud', 'contains', 'subscriptions', 'Apple iCloud', 220),
  ('openai', 'contains', 'subscriptions', 'OpenAI', 220),
  ('chatgpt', 'contains', 'subscriptions', 'ChatGPT Plus', 220),
  -- Rent & Housing
  ('nobroker', 'contains', 'rent', 'NoBroker', 200),
  ('cred rent', 'contains', 'rent', 'CRED Rent', 210),
  ('house rent', 'contains', 'rent', 'House Rent', 200),
  ('mygate', 'contains', 'rent', 'MyGate Society', 200),
  ('maintenance', 'contains', 'rent', null, 120),
  -- Health
  ('apollo pharmacy', 'contains', 'health', 'Apollo Pharmacy', 210),
  ('pharmeasy', 'contains', 'health', 'PharmEasy', 210),
  ('tata 1mg', 'contains', 'health', 'Tata 1mg', 210),
  ('practo', 'contains', 'health', 'Practo', 210),
  ('hospital', 'contains', 'health', null, 130),
  ('pharmacy', 'contains', 'health', null, 130),
  -- Entertainment
  ('bookmyshow', 'contains', 'entertainment', 'BookMyShow', 210),
  ('pvr', 'contains', 'entertainment', 'PVR Cinemas', 190),
  ('inox', 'contains', 'entertainment', 'INOX Movies', 190),
  -- Travel
  ('irctc', 'contains', 'travel', 'IRCTC', 210),
  ('makemytrip', 'contains', 'travel', 'MakeMyTrip', 210),
  ('goibibo', 'contains', 'travel', 'Goibibo', 210),
  ('cleartrip', 'contains', 'travel', 'Cleartrip', 210),
  ('indigo', 'contains', 'travel', 'IndiGo', 200),
  ('air india', 'contains', 'travel', 'Air India', 200),
  ('redbus', 'contains', 'travel', 'redBus', 210),
  -- Investments
  ('zerodha', 'contains', 'investments', 'Zerodha', 210),
  ('groww', 'contains', 'investments', 'Groww', 210),
  ('kuvera', 'contains', 'investments', 'Kuvera', 210),
  ('iccl', 'contains', 'investments', 'Mutual Fund SIP', 190),
  ('bse star', 'contains', 'investments', 'Mutual Fund SIP', 190),
  -- Cash & ATM
  ('atm wdl', 'contains', 'cash', 'ATM Withdrawal', 220),
  ('atm-cash', 'contains', 'cash', 'ATM Withdrawal', 220),
  ('nwd-', 'contains', 'cash', 'ATM Withdrawal', 210),
  -- Education
  ('udemy', 'contains', 'education', 'Udemy', 200),
  ('coursera', 'contains', 'education', 'Coursera', 200),
  ('tuition', 'contains', 'education', null, 140),
  -- Fees & Charges
  ('sms charge', 'contains', 'fees', 'Bank SMS Charges', 200),
  ('annual fee', 'contains', 'fees', 'Annual Fee', 200),
  ('late fee', 'contains', 'fees', 'Late Fee', 200),
  -- Income / Refunds / Transfers
  ('salary', 'contains', 'income', 'Salary', 180),
  ('int.pd', 'contains', 'income', 'Bank Interest', 200),
  ('interest credit', 'contains', 'income', 'Bank Interest', 200),
  ('cashback', 'contains', 'refund', 'Cashback', 190),
  ('refund', 'contains', 'refund', 'Refund', 180),
  ('self transfer', 'contains', 'transfer', 'Self Transfer', 220),
  ('own account', 'contains', 'transfer', 'Self Transfer', 220)
) as v(pattern, match_type, slug, clean_name, priority)
join cat c on c.slug = v.slug
where not exists (
  select 1 from public.merchant_rules r
  where r.is_system = true and r.pattern = v.pattern and r.match_type = v.match_type
);

-- -----------------------------------------------------------------------------
-- 7. Optional Private Storage Bucket for Statement Archives
-- -----------------------------------------------------------------------------
-- Run separately if your project has Storage enabled:
--
-- insert into storage.buckets (id, name, public)
-- values ('statements', 'statements', false)
-- on conflict (id) do nothing;
--
-- create policy "statements_storage_insert_own" on storage.objects
--   for insert to authenticated
--   with check (bucket_id = 'statements' and (storage.foldername(name))[1] = (select auth.uid())::text);
--
-- create policy "statements_storage_select_own" on storage.objects
--   for select to authenticated
--   using (bucket_id = 'statements' and (storage.foldername(name))[1] = (select auth.uid())::text);
--
-- create policy "statements_storage_delete_own" on storage.objects
--   for delete to authenticated
--   using (bucket_id = 'statements' and (storage.foldername(name))[1] = (select auth.uid())::text);
