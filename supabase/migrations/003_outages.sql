-- 003_outages.sql  (spec 035, SLICE 2 PREPARATION)
-- *** NOT NEEDED FOR SLICE 1. Do not paste this until slice 2 (down / back messages). ***
-- Nothing in 001 or 002 depends on it.
--
-- check_outages() is the 5-minute rule as a job. Run it once a minute.
--   * opens ONE outage per site once the site has been silent for 5 minutes;
--   * closes it when a new report arrives (sets back_at);
--   * never opens an outage unless THIS job has itself been watching for 5 minutes, so a
--     database that was paused / restored / just started does not report every box "down";
--   * leaves down_sent / back_sent = false; the notify function sets them to true after it
--     sends the message.
--
-- How "watching" is known: service_state.last_run is stamped on every run. If more than
-- 2 minutes passed since the previous run (database was down, paused, or the job stopped),
-- watching_since restarts at now(). LIMIT: the first 5 minutes after any gap are blind by
-- design, and a job that silently stopped looks the same as "nothing to report".
-- pg_postmaster_start_time() is not used: it does not move when Supabase pauses/resumes a
-- project in every case, so a job-owned stamp is the safer clock.

create table if not exists public.service_state (
  id             int primary key check (id = 1),
  last_run       timestamptz,
  watching_since timestamptz
);
alter table public.service_state enable row level security;
revoke all on public.service_state from public, anon, authenticated;
insert into public.service_state (id) values (1) on conflict do nothing;

-- At most one OPEN outage per site.
create unique index if not exists outage_one_open_per_site
  on public.outage (site_id) where back_at is null;

create or replace function public.check_outages()
returns table (opened int, closed int, watching boolean)
language plpgsql
security definer
set search_path = public, extensions, pg_temp
as $$
declare
  prev_run   timestamptz;
  watch_from timestamptz;
  n_open     int := 0;
  n_close    int := 0;
begin
  select s.last_run, s.watching_since into prev_run, watch_from
  from public.service_state s where s.id = 1 for update;

  if watch_from is null or prev_run is null or now() - prev_run > interval '2 minutes' then
    watch_from := now();
  end if;
  update public.service_state set last_run = now(), watching_since = watch_from where id = 1;

  -- Close: a report newer than the moment the outage started.
  with c as (
    update public.outage o
       set back_at = now()
      from public.site_status st
     where o.back_at is null and st.site_id = o.site_id and st.received_at > o.since
    returning 1)
  select count(*) into n_close from c;

  -- Open: only after 5 minutes of this job's own watching, one per site.
  if now() - watch_from >= interval '5 minutes' then
    with i as (
      insert into public.outage (site_id, since)
      select st.site_id, st.received_at
        from public.site_status st
       where st.received_at < now() - interval '5 minutes'
         and not exists (select 1 from public.outage o where o.site_id = st.site_id and o.back_at is null)
      on conflict do nothing
      returning 1)
    select count(*) into n_open from i;
  end if;

  return query select n_open, n_close, (now() - watch_from >= interval '5 minutes');
end;
$$;

revoke all on function public.check_outages() from public, anon, authenticated;
-- Callable by the owner's secret key / SQL editor / pg_cron only.
grant execute on function public.check_outages() to service_role;

-- Schedule (run ONCE, in the SQL editor, when slice 2 starts; needs the pg_cron extension:
-- Dashboard > Database > Extensions > pg_cron). Left commented out on purpose.
--
--   select cron.schedule('vg-check-outages', '* * * * *', $$select public.check_outages()$$);
--
-- To stop it:   select cron.unschedule('vg-check-outages');
