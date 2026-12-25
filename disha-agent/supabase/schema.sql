-- DISHA Supabase schema for LoadSaathi integration
-- Run this in the LoadSaathi Supabase SQL Editor.
-- Creates missing tables (user_profiles, disha_idempotency_keys, milestones,
-- support_tickets) and enables RLS + policies on every table DISHA reads or
-- writes through the caller JWT. Idempotent and safe against LoadSaathi
-- production schema: user_profiles is dropped first when it exists as a view,
-- every ALTER TABLE / CREATE INDEX is guarded, and policies use
-- DROP POLICY IF EXISTS + CREATE POLICY.

-- ---------------------------------------------------------------------------
-- 1. user_profiles — Disha onboarding profile linked to Clerk sub
--    LoadSaathi production has users.user_type, not user_profiles.
--    If user_profiles exists as a view (not a table), drop it first so the
--    subsequent ALTER TABLE / CREATE POLICY steps target a real table.
-- ---------------------------------------------------------------------------
do $$
begin
  if exists (
    select 1 from pg_views where schemaname = 'public' and viewname = 'user_profiles'
  ) then
    execute 'drop view if exists public.user_profiles cascade';
  end if;
end $$;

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
-- 3. RLS on existing LoadSaathi tables — caller JWT (auth.uid()) is the boundary
-- ---------------------------------------------------------------------------

-- trips (trucker availability) — LoadSaathi uses trucker_id
do $$
begin
  if exists (
    select 1 from information_schema.tables
    where table_schema = 'public' and table_name = 'trips'
  )
  and not exists (
    select 1 from pg_class c
    join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'public' and c.relname = 'trips' and c.relrowsecurity
  ) then
    execute 'alter table public.trips enable row level security';
  end if;
end $$;
drop policy if exists "trips read own or pending" on public.trips;
create policy "trips read own or pending" on public.trips
  for select using (auth.uid()::text = trucker_id or status = 'active');

-- requests (shipper loads) — LoadSaathi uses shipper_id; there are NO
-- origin_city / destination_city columns on requests, so no pending-dedupe
-- index is created here (the idempotency guard lives on shipment_requests).
do $$
begin
  if exists (
    select 1 from information_schema.tables
    where table_schema = 'public' and table_name = 'requests'
  )
  and not exists (
    select 1 from pg_class c
    join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'public' and c.relname = 'requests' and c.relrowsecurity
  ) then
    execute 'alter table public.requests enable row level security';
  end if;
end $$;
drop policy if exists "requests read own or pending" on public.requests;
create policy "requests read own or pending" on public.requests
  for select using (auth.uid()::text = shipper_id or status = 'pending');
drop policy if exists "requests insert own" on public.requests;
create policy "requests insert own" on public.requests
  for insert with check (auth.uid()::text = shipper_id);
drop policy if exists "requests update own" on public.requests;
create policy "requests update own" on public.requests
  for update using (auth.uid()::text = shipper_id);

-- shipment_requests (offers) — LoadSaathi uses shipment_id, trucker_id, shipper_id
do $$
begin
  if exists (
    select 1 from information_schema.tables
    where table_schema = 'public' and table_name = 'shipment_requests'
  )
  and not exists (
    select 1 from pg_class c
    join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'public' and c.relname = 'shipment_requests' and c.relrowsecurity
  ) then
    execute 'alter table public.shipment_requests enable row level security';
  end if;
end $$;
drop policy if exists "offers read own request or own offer" on public.shipment_requests;
create policy "offers read own request or own offer" on public.shipment_requests
  for select using (
    auth.uid()::text = shipper_id or
    auth.uid()::text = trucker_id or
    exists (select 1 from public.shipments s where s.id = shipment_requests.shipment_id and s.shipper_id = auth.uid()::text)
  );
drop policy if exists "offers insert own trucker" on public.shipment_requests;
create policy "offers insert own trucker" on public.shipment_requests
  for insert with check (auth.uid()::text = trucker_id);

-- Database-level duplicate guard: at most one accepted offer per shipment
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
-- 4. notifications (exists in LoadSaathi: user_id, message, is_read default
--    false, type, title, related_trip_id, related_shipment_request_id)
-- ---------------------------------------------------------------------------
do $$
begin
  if exists (
    select 1 from information_schema.tables
    where table_schema = 'public' and table_name = 'notifications'
  )
  and not exists (
    select 1 from pg_class c
    join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'public' and c.relname = 'notifications' and c.relrowsecurity
  ) then
    execute 'alter table public.notifications enable row level security';
  end if;
end $$;
drop policy if exists "notifications read own" on public.notifications;
create policy "notifications read own" on public.notifications
  for select using (auth.uid()::text = user_id);
drop policy if exists "notifications counterparty insert" on public.notifications;
create policy "notifications counterparty insert" on public.notifications
  for insert with check (
    auth.uid()::text = user_id
    OR EXISTS (
      SELECT 1 FROM public.shipment_requests sr
      WHERE sr.id = notifications.related_shipment_request_id
        AND (sr.trucker_id = auth.uid()::text OR sr.shipper_id = auth.uid()::text)
    )
    OR EXISTS (
      SELECT 1 FROM public.trips t
      WHERE t.id = notifications.related_trip_id
        AND t.trucker_id = auth.uid()::text
    )
  );

-- ---------------------------------------------------------------------------
-- 5. driver_locations (exists in LoadSaathi; used for tracking)
-- ---------------------------------------------------------------------------
do $$
begin
  if exists (
    select 1 from information_schema.tables
    where table_schema = 'public' and table_name = 'driver_locations'
  )
  and not exists (
    select 1 from pg_class c
    join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'public' and c.relname = 'driver_locations' and c.relrowsecurity
  ) then
    execute 'alter table public.driver_locations enable row level security';
  end if;
end $$;
drop policy if exists "driver locations read own trip" on public.driver_locations;
create policy "driver locations read own trip" on public.driver_locations
  for select using (
    auth.uid()::text = driver_id
    OR EXISTS (
      SELECT 1 FROM public.trips t WHERE t.id = driver_locations.trip_id AND t.trucker_id = auth.uid()::text
    )
  );

-- ---------------------------------------------------------------------------
-- 6. Disha-specific tables — milestones and support_tickets do not exist yet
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
-- End of schema
-- ---------------------------------------------------------------------------
