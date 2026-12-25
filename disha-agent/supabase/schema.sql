-- =====================================================================
-- DISHA Supabase schema documentation (READ THIS FIRST)
-- =====================================================================
-- This file is NOT a runnable production migration. It is split into four
-- clearly separated parts with different status:
--
-- A. DEMO/REFERENCE SCHEMA (the CREATE TABLE blocks below, historical):
--    DISHA-shaped tables (transporter_user_id, shipper_user_id, goods,
--    budget_inr, notifications title/body/read, ...) showing the RLS
--    design pattern DISHA was originally built against. These definitions
--    do NOT represent the current production LoadSaathi schema and must
--    NOT be run wholesale against the live project: on production most
--    CREATE TABLE statements are no-ops (IF NOT EXISTS) but the policy
--    statements reference columns that do not exist there and would fail
--    partway through.
--
-- B. PRODUCTION SCHEMA ASSUMPTIONS (what app/db/supabase.py expects):
--    trips(trucker_id, available_capacity_tonnes, vehicle_number NOT NULL,
--    price_per_tonne NOT NULL), shipments(shipper_id, goods_description,
--    departure_date, pickup_address/delivery_address NOT NULL,
--    budget_per_tonne), shipment_requests(shipment_id, trucker_id,
--    shipper_id, proposed_price_per_tonne, message; no trip_id),
--    notifications(message, is_read), profiles(id, user_type),
--    driver_locations(driver_id, trip_id, lat/lng, is_sharing).
--    The authoritative definitions and RLS policies for these tables live
--    in the LoadSaathi application repository / live database, NOT here.
--
-- C. ADDITIVE P0 MIGRATION (final section of this file): idempotency
--    table plus partial unique indexes. Additive and production-shaped,
--    but still apply on STAGING first only, after duplicate cleanup.
--    Never execute this whole file against any database as a "migration".
--
-- D. UNVERIFIED PRODUCTION REQUIREMENTS (must be confirmed on staging):
--    live RLS policy contents per table, Clerk JWT template claim mapping
--    (auth.uid() vs auth.users ids), cross-user notification insertion
--    under caller JWTs, shipper visibility of milestone rows, GPS sharing
--    semantics, and status CHECK constraints. See the P0 section comments.
--
-- Auth model (both schemas): caller JWT forwarded per request (anon key +
-- Bearer), RLS is the database authorization boundary, service-role key is
-- never used by DISHA. Demo SQLite (app/db/sqlite.py) is unaffected by
-- this file.

create extension if not exists pgcrypto;

-- =====================================================================
-- trips
-- =====================================================================
create table if not exists trips (
    id uuid primary key default gen_random_uuid(),
    transporter_user_id uuid not null references auth.users(id),
    origin_city text not null,
    destination_city text not null,
    departure_date text,
    capacity_tonnes real,
    price_per_tonne real,
    vehicle_type text,
    reliability_score real default 0.8,
    status text default 'active',
    note text default '',
    source text default 'synthetic_seed_data',
    created_at timestamptz not null default now()
);

comment on table trips is 'Live Supabase table: available trips (marketplace browse). Not demo SQLite.';
comment on column trips.transporter_user_id is 'Owner of the trip; maps to JWT sub via auth.uid().';
comment on column trips.origin_city is 'Origin city (normalised).';
comment on column trips.destination_city is 'Destination city (normalised).';
comment on column trips.departure_date is 'Departure date; used for ordering search results.';
comment on column trips.status is 'Trip status (e.g. active).';

-- =====================================================================
-- shipments
-- =====================================================================
create table if not exists shipments (
    id uuid primary key default gen_random_uuid(),
    shipper_user_id uuid not null references auth.users(id),
    origin_city text not null,
    destination_city text not null,
    pickup_date text,
    weight_tonnes real,
    goods text,
    vehicle_type text,
    budget_inr real,
    status text default 'pending',
    note text default '',
    source text default 'synthetic_seed_data',
    created_at timestamptz not null default now()
);

comment on table shipments is 'Live Supabase table: shipments posted by shippers. Not demo SQLite.';
comment on column shipments.shipper_user_id is 'Owner of the shipment; maps to JWT sub via auth.uid().';
comment on column shipments.origin_city is 'Origin city (normalised).';
comment on column shipments.destination_city is 'Destination city (normalised).';
comment on column shipments.pickup_date is 'Pickup date; used for ordering pending shipments.';
comment on column shipments.goods is 'Goods description.';
comment on column shipments.weight_tonnes is 'Weight in tonnes.';
comment on column shipments.budget_inr is 'Shipper budget in INR.';
comment on column shipments.status is 'Shipment status (e.g. pending).';

-- =====================================================================
-- requests
-- =====================================================================
create table if not exists requests (
    id uuid primary key default gen_random_uuid(),
    shipper_user_id uuid not null references auth.users(id),
    origin_city text not null,
    destination_city text not null,
    goods text,
    weight_tonnes real,
    vehicle_type text,
    pickup_date text,
    budget_inr real,
    status text default 'pending',
    created_at timestamptz not null default now(),
    confirmed_at timestamptz,
    note text default '',
    source text default 'synthetic_seed_data'
);

comment on table requests is 'Live Supabase table: shipment requests created by shippers. Not demo SQLite.';
comment on column requests.shipper_user_id is 'Owner of the request; maps to JWT sub via auth.uid().';
comment on column requests.status is 'Request status (pending/confirmed).';
comment on column requests.confirmed_at is 'Timestamp when the request was confirmed.';
comment on column requests.created_at is 'Request creation timestamp; used for ordering.';

-- =====================================================================
-- shipment_requests
-- =====================================================================
create table if not exists shipment_requests (
    id uuid primary key default gen_random_uuid(),
    request_id uuid not null references requests(id) on delete cascade,
    transporter_user_id uuid not null references auth.users(id),
    trip_id uuid references trips(id),
    price_inr real,
    status text default 'pending',
    created_at timestamptz not null default now(),
    decided_at timestamptz,
    note text default '',
    source text default 'synthetic_seed_data'
);

comment on table shipment_requests is 'Live Supabase table: transporter offers on shipment requests (offers). Not demo SQLite.';
comment on column shipment_requests.request_id is 'The request being offered on.';
comment on column shipment_requests.transporter_user_id is 'Owner of the offer; maps to JWT sub via auth.uid().';
comment on column shipment_requests.trip_id is 'Optional trip linked to the offer.';
comment on column shipment_requests.price_inr is 'Offer price in INR.';
comment on column shipment_requests.status is 'Offer status (pending/accepted).';
comment on column shipment_requests.decided_at is 'Timestamp when the offer was decided (accepted).';
comment on column shipment_requests.created_at is 'Offer creation timestamp; used for ordering.';

-- =====================================================================
-- notifications
-- =====================================================================
create table if not exists notifications (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id),
    type text,
    title text,
    body text,
    read boolean default false,
    created_at timestamptz not null default now()
);

comment on table notifications is 'Live Supabase table: per-user notifications. Not demo SQLite.';
comment on column notifications.user_id is 'Notification recipient; maps to JWT sub via auth.uid().';
comment on column notifications.read is 'Read flag (boolean).';
comment on column notifications.created_at is 'Notification creation timestamp; used for ordering.';

-- =====================================================================
-- Row Level Security (RLS)
-- auth.uid() == JWT sub claim. Service-role key is never used.
-- =====================================================================
alter table trips enable row level security;
alter table shipments enable row level security;
alter table requests enable row level security;
alter table shipment_requests enable row level security;
alter table notifications enable row level security;

-- trips: browseable by all authenticated users; mutations restricted to the transporter owner.
create policy "trips_select_authenticated" on trips
    for select to authenticated
    using (true);
create policy "trips_insert_transporter" on trips
    for insert to authenticated
    with check (transporter_user_id = auth.uid());
create policy "trips_update_transporter" on trips
    for update to authenticated
    using (transporter_user_id = auth.uid())
    with check (transporter_user_id = auth.uid());
create policy "trips_delete_transporter" on trips
    for delete to authenticated
    using (transporter_user_id = auth.uid());

-- shipments: browseable by all authenticated users; mutations restricted to the shipper owner.
create policy "shipments_select_authenticated" on shipments
    for select to authenticated
    using (true);
create policy "shipments_insert_shipper" on shipments
    for insert to authenticated
    with check (shipper_user_id = auth.uid());
create policy "shipments_update_shipper" on shipments
    for update to authenticated
    using (shipper_user_id = auth.uid())
    with check (shipper_user_id = auth.uid());
create policy "shipments_delete_shipper" on shipments
    for delete to authenticated
    using (shipper_user_id = auth.uid());

-- requests: browseable by all authenticated users (transporters browse to make offers);
-- mutations restricted to the shipper owner.
create policy "requests_select_authenticated" on requests
    for select to authenticated
    using (true);
create policy "requests_insert_shipper" on requests
    for insert to authenticated
    with check (shipper_user_id = auth.uid());
create policy "requests_update_shipper" on requests
    for update to authenticated
    using (shipper_user_id = auth.uid())
    with check (shipper_user_id = auth.uid());
create policy "requests_delete_shipper" on requests
    for delete to authenticated
    using (shipper_user_id = auth.uid());

-- shipment_requests: a transporter owns their offer; the shipper of the linked request can
-- read/accept offers on that request.
create policy "shipment_requests_select_owner_or_shipper" on shipment_requests
    for select to authenticated
    using (
        transporter_user_id = auth.uid()
        or request_id in (select id from requests where shipper_user_id = auth.uid())
    );
create policy "shipment_requests_insert_transporter" on shipment_requests
    for insert to authenticated
    with check (transporter_user_id = auth.uid());
create policy "shipment_requests_update_owner_or_shipper" on shipment_requests
    for update to authenticated
    using (
        transporter_user_id = auth.uid()
        or request_id in (select id from requests where shipper_user_id = auth.uid())
    )
    with check (
        transporter_user_id = auth.uid()
        or request_id in (select id from requests where shipper_user_id = auth.uid())
    );
create policy "shipment_requests_delete_transporter" on shipment_requests
    for delete to authenticated
    using (transporter_user_id = auth.uid());

-- notifications: the recipient user owns their notifications.
create policy "notifications_select_user" on notifications
    for select to authenticated
    using (user_id = auth.uid());
create policy "notifications_insert_user" on notifications
    for insert to authenticated
    with check (user_id = auth.uid());
create policy "notifications_update_user" on notifications
    for update to authenticated
    using (user_id = auth.uid())
    with check (user_id = auth.uid());
create policy "notifications_delete_user" on notifications
    for delete to authenticated
    using (user_id = auth.uid());

-- =====================================================================
-- Indexes on commonly queried columns
-- =====================================================================
create index if not exists idx_trips_cities on trips(origin_city, destination_city);
create index if not exists idx_trips_status on trips(status);
create index if not exists idx_shipments_cities on shipments(origin_city, destination_city);
create index if not exists idx_shipments_status on shipments(status);
create index if not exists idx_shipments_pickup_date on shipments(pickup_date);
create index if not exists idx_requests_shipper on requests(shipper_user_id);
create index if not exists idx_requests_status on requests(status);
create index if not exists idx_requests_created_at on requests(created_at desc);
create index if not exists idx_shipment_requests_request on shipment_requests(request_id);
create index if not exists idx_shipment_requests_transporter on shipment_requests(transporter_user_id);
create index if not exists idx_shipment_requests_status on shipment_requests(status);
create index if not exists idx_shipment_requests_created_at on shipment_requests(created_at desc);
create index if not exists idx_notifications_user on notifications(user_id);
create index if not exists idx_notifications_read on notifications(read);
create index if not exists idx_notifications_created_at on notifications(created_at desc);

-- =====================================================================
-- milestones (used by SupabaseStore.record_milestone / get_milestones;
-- previously missing, so live tracking writes failed)
-- =====================================================================
create table if not exists milestones (
    id uuid primary key default gen_random_uuid(),
    trip_id uuid not null references trips(id) on delete cascade,
    user_id uuid not null references auth.users(id),
    milestone text not null,
    note text default '',
    created_at timestamptz not null default now()
);

alter table milestones enable row level security;

create policy "milestones_select_parties" on milestones
    for select to authenticated
    using (
        user_id = auth.uid()
        or trip_id in (select id from trips where transporter_user_id = auth.uid())
    );
create policy "milestones_insert_transporter" on milestones
    for insert to authenticated
    with check (
        user_id = auth.uid()
        and trip_id in (select id from trips where transporter_user_id = auth.uid())
    );

create index if not exists idx_milestones_trip on milestones(trip_id);
create index if not exists idx_milestones_created_at on milestones(created_at);

-- =====================================================================
-- support_tickets (used by SupabaseStore.create_support_ticket)
-- =====================================================================
create table if not exists support_tickets (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id),
    subject text not null,
    description text default '',
    status text default 'open',
    priority text default 'medium',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

alter table support_tickets enable row level security;

create policy "support_tickets_select_user" on support_tickets
    for select to authenticated
    using (user_id = auth.uid());
create policy "support_tickets_insert_user" on support_tickets
    for insert to authenticated
    with check (user_id = auth.uid());
create policy "support_tickets_update_user" on support_tickets
    for update to authenticated
    using (user_id = auth.uid())
    with check (user_id = auth.uid());

create index if not exists idx_support_tickets_user on support_tickets(user_id);
create index if not exists idx_support_tickets_created_at on support_tickets(created_at desc);

-- =====================================================================
-- Load/trip detail columns (DISHA collects these only when the user states
-- them; never backfilled with invented values). Run manually against the
-- LoadSaathi Supabase project only when you are ready to go live with the
-- fields. SupabaseStore does not send these columns yet, so adding them is
-- safe before/without a DISHA deploy.
-- =====================================================================
alter table shipments add column if not exists dimensions text default '';
alter table shipments add column if not exists handling_instructions text default '';
alter table shipments add column if not exists time_window text default '';
alter table trips add column if not exists flexible_stops text default '';

-- =====================================================================
-- P0 booking-lifecycle repair (additive, production-schema aligned).
-- DO NOT run the DISHA-shaped table definitions above against the live
-- LoadSaathi project: SupabaseStore expects production columns
-- (shipments.shipper_id/goods_description/departure_date/budget_per_tonne,
-- trips.trucker_id/available_capacity_tonnes/vehicle_number,
-- shipment_requests.shipment_id/trucker_id/proposed_price_per_tonne).
-- Apply ONLY this section, on staging first, after checking for existing
-- duplicate pending rows that would violate the partial unique index.
-- =====================================================================
create table if not exists disha_idempotency_keys (
    user_id uuid not null,
    idempotency_key text not null,
    request_id uuid not null,
    created_at timestamptz not null default now(),
    primary key (user_id, idempotency_key)
);

alter table disha_idempotency_keys enable row level security;

create policy "disha_idempotency_keys_select_user" on disha_idempotency_keys
    for select to authenticated
    using (user_id = auth.uid());
create policy "disha_idempotency_keys_insert_user" on disha_idempotency_keys
    for insert to authenticated
    with check (user_id = auth.uid());

-- One pending load per shipper+route+cargo+weight at the database level.
-- Run a duplicate cleanup query BEFORE creating this index on live data:
--   select shipper_id, origin_city, destination_city,
--          lower(goods_description), weight_tonnes, count(*)
--   from shipments where status='pending'
--   group by 1,2,3,4,5 having count(*) > 1;
create unique index if not exists idx_shipments_pending_dedupe
    on shipments(shipper_id, origin_city, destination_city, lower(goods_description), weight_tonnes)
    where status = 'pending';

-- One accepted offer per shipment at the database level (belt and braces
-- alongside the filtered-PATCH guard in SupabaseStore.accept_offer).
create unique index if not exists idx_shipment_requests_one_accepted
    on shipment_requests(shipment_id)
    where status = 'accepted';
