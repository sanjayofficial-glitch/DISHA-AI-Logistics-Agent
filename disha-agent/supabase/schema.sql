-- ===========================================================================
-- WARNING — DISHA-ONLY ADDITIVE SCHEMA. STAGING ONLY.
-- ===========================================================================
-- This file is STRICTLY for DISHA-only additive tables in a STAGING
-- Supabase project. It must NEVER be run against production LoadSaathi.
--
-- It intentionally does NOT:
--   * drop/recreate any LoadSaathi view (no DROP VIEW ... CASCADE, ever);
--   * enable RLS on, or create/replace policies for, LoadSaathi-owned
--     tables (`requests`, `notifications`, `driver_locations`, `trips`,
--     `shipment_requests`, `shipments`). LoadSaathi owns those policies.
--
-- It only creates DISHA-owned tables (`user_profiles`,
-- `disha_idempotency_keys`, `milestones`, `support_tickets`) with their own
-- RLS policies, plus one guarded additive unique index (one accepted offer
-- per shipment). If `user_profiles` already exists as a LoadSaathi view in
-- staging, stop and resolve that conflict manually in staging — this file
-- will not drop it for you.
-- ===========================================================================

-- ---------------------------------------------------------------------------
-- 1. user_profiles — DISHA onboarding profile (DISHA-owned table)
--    LOADSAATHI CONFLICT (verified 2026-12-31): LoadSaathi defines
--    `public.user_profiles` as a VIEW over `users`
--    (20261204_security_audit_fixes.sql:37, security_invoker, SELECT granted
--    to authenticated, exposes id + user_type). In a LoadSaathi-based
--    staging project SKIP this whole section: CREATE POLICY below cannot
--    target a view. DISHA's role fallback reads `user_type` from that view
--    fine; DISHA onboarding profiles remain in the backend SQLite store
--    until a renamed DISHA table (e.g. disha_user_profiles) is decided.
-- ---------------------------------------------------------------------------
create table if not exists public.user_profiles (
  id uuid primary key default gen_random_uuid(),
  user_id text unique not null,
  role text not null check (role in ('shipper','trucker','admin')),
  onboarding_completed boolean default false,
  base_city text,
  cargo_or_truck_type text,
  created_at timestamptz default now(),
  updated_at timestamptz default now()
);

do $$
begin
  if exists (
    select 1 from information_schema.tables
    where table_schema = 'public' and table_name = 'user_profiles'
  )
  and not exists (
    select 1 from pg_class c
    join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'public' and c.relname = 'user_profiles' and c.relrowsecurity
  ) then
    execute 'alter table public.user_profiles enable row level security';
  end if;
end $$;
drop policy if exists "users manage own profile" on public.user_profiles;
create policy "users manage own profile" on public.user_profiles
  for all using (auth.uid()::text = user_id)
  with check (auth.uid()::text = user_id);

-- ---------------------------------------------------------------------------
-- 2. disha_idempotency_keys — idempotency for create_shipment_request
-- ---------------------------------------------------------------------------
create table if not exists public.disha_idempotency_keys (
  user_id text not null,
  idempotency_key text not null,
  request_id text not null,
  created_at timestamptz default now(),
  primary key (user_id, idempotency_key)
);

do $$
begin
  if exists (
    select 1 from information_schema.tables
    where table_schema = 'public' and table_name = 'disha_idempotency_keys'
  )
  and not exists (
    select 1 from pg_class c
    join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'public' and c.relname = 'disha_idempotency_keys' and c.relrowsecurity
  ) then
    execute 'alter table public.disha_idempotency_keys enable row level security';
  end if;
end $$;
drop policy if exists "users manage own idempotency keys" on public.disha_idempotency_keys;
create policy "users manage own idempotency keys" on public.disha_idempotency_keys
  for all using (auth.uid()::text = user_id)
  with check (auth.uid()::text = user_id);

-- ---------------------------------------------------------------------------
-- 3. Additive index only (no policies on LoadSaathi tables)
--    Database-level duplicate guard: at most one accepted offer per shipment.
-- ---------------------------------------------------------------------------
do $$
begin
  if exists (
    select 1 from information_schema.columns
    where table_schema = 'public' and table_name = 'shipment_requests' and column_name = 'shipment_id'
  )
  and exists (
    select 1 from information_schema.columns
    where table_schema = 'public' and table_name = 'shipment_requests' and column_name = 'status'
  ) then
    execute 'create unique index if not exists idx_one_accepted_per_shipment
      on public.shipment_requests (shipment_id)
      where status = ''accepted''';
  end if;
end $$;

-- ---------------------------------------------------------------------------
-- 4. Disha-specific tables — milestones and support_tickets
-- ---------------------------------------------------------------------------
create table if not exists public.milestones (
  id text primary key default gen_random_uuid()::text,
  trip_id text not null,
  user_id text not null,
  milestone text not null,
  note text default '',
  created_at timestamptz default now()
);

do $$
begin
  if exists (
    select 1 from information_schema.tables
    where table_schema = 'public' and table_name = 'milestones'
  )
  and not exists (
    select 1 from pg_class c
    join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'public' and c.relname = 'milestones' and c.relrowsecurity
  ) then
    execute 'alter table public.milestones enable row level security';
  end if;
end $$;
drop policy if exists "milestones read own trip" on public.milestones;
create policy "milestones read own trip" on public.milestones
  for select using (
    exists (select 1 from public.trips t where t.id = milestones.trip_id and t.trucker_id = auth.uid()::text)
  );
drop policy if exists "milestones insert own trip" on public.milestones;
create policy "milestones insert own trip" on public.milestones
  for insert with check (
    exists (select 1 from public.trips t where t.id = milestones.trip_id and t.trucker_id = auth.uid()::text)
  );

create table if not exists public.support_tickets (
  id text primary key default gen_random_uuid()::text,
  user_id text not null,
  subject text not null,
  description text,
  status text default 'open',
  priority text default 'medium',
  created_at timestamptz default now(),
  updated_at timestamptz default now()
);

do $$
begin
  if exists (
    select 1 from information_schema.tables
    where table_schema = 'public' and table_name = 'support_tickets'
  )
  and not exists (
    select 1 from pg_class c
    join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'public' and c.relname = 'support_tickets' and c.relrowsecurity
  ) then
    execute 'alter table public.support_tickets enable row level security';
  end if;
end $$;
drop policy if exists "tickets read own" on public.support_tickets;
create policy "tickets read own" on public.support_tickets
  for select using (auth.uid()::text = user_id);
drop policy if exists "tickets insert own" on public.support_tickets;
create policy "tickets insert own" on public.support_tickets
  for insert with check (auth.uid()::text = user_id);

-- ---------------------------------------------------------------------------
-- End of schema (DISHA-only additive, staging only)
-- ---------------------------------------------------------------------------
