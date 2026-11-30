-- 001_tables.sql  (spec 035, task T002)
-- The tables of the unified accounts project. Safe to paste more than once.
-- Contains no secret: a site's secret is stored only as a SHA-256 hash.
--
-- Rule of access: row security is ON for every table. A signed-in person may
-- read exactly one thing directly: their OWN row in `assignment`. Everything
-- else goes through the functions in 002_functions.sql. `anon` gets nothing.
-- The owner's secret key (service role) and the SQL editor (postgres) bypass
-- row security by design.

create extension if not exists pgcrypto with schema extensions;

-- One row per box / site.
create table if not exists public.site (
  id          text primary key,
  name        text not null,
  secret_hash text not null,                      -- encode(digest(secret,'sha256'),'hex')
  created_at  timestamptz not null default now()
);

-- Which site a person belongs to, and as what. One site per person.
create table if not exists public.assignment (
  user_id     uuid primary key references auth.users (id) on delete cascade,
  site_id     text not null references public.site (id) on delete cascade,
  role        text not null check (role in ('admin', 'it')),
  assigned_at timestamptz not null default now()
);
create index if not exists assignment_site_idx on public.assignment (site_id);

-- Who gets the "box is down" message for a site (slice 2).
create table if not exists public.alert_recipient (
  user_id uuid not null references auth.users (id) on delete cascade,
  site_id text not null references public.site (id) on delete cascade,
  primary key (user_id, site_id)
);

-- The last report of each site. received_at is the DATABASE clock, never the box's.
create table if not exists public.site_status (
  site_id     text primary key references public.site (id) on delete cascade,
  received_at timestamptz not null default now(),
  body        jsonb not null
);

-- A period of silence from a site (slice 2; see 003_outages.sql).
create table if not exists public.outage (
  id        bigint generated always as identity primary key,
  site_id   text not null references public.site (id) on delete cascade,
  since     timestamptz not null,
  down_sent boolean not null default false,
  back_at   timestamptz,
  back_sent boolean not null default false
);
create index if not exists outage_site_idx on public.outage (site_id);

-- Every change the owner makes, written BEFORE the change.
create table if not exists public.audit (
  id      bigint generated always as identity primary key,
  at      timestamptz not null default now(),
  actor   text not null,
  action  text not null,
  subject text,
  detail  text
);

-- Row security on, for every table.
alter table public.site            enable row level security;
alter table public.assignment      enable row level security;
alter table public.alert_recipient enable row level security;
alter table public.site_status     enable row level security;
alter table public.outage          enable row level security;
alter table public.audit           enable row level security;

-- Supabase hands new tables to anon / authenticated by default. Take it all back,
-- then give back exactly one thing.
revoke all on public.site, public.assignment, public.alert_recipient,
              public.site_status, public.outage, public.audit
  from public, anon, authenticated;
revoke all on all sequences in schema public from anon, authenticated;

grant select on public.assignment to authenticated;

-- The ONLY policy for signed-in people: read your own assignment row.
drop policy if exists assignment_select_own on public.assignment;
create policy assignment_select_own on public.assignment
  for select to authenticated
  using (user_id = auth.uid());
-- No other policy exists: with RLS on, everything else is denied to anon / authenticated.
