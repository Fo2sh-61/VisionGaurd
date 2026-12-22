-- 006_box_try.sql  (spec 049)
-- 1. May this box check one more email and password against the website's accounts? Called by the
-- Edge Function `box-mail` before it asks. Every try counts, right or wrong, so a stolen box
-- secret is no way to guess passwords in a stream.
-- Safe to paste more than once. Paste 001 and 002 first. No secret is in this file.

create table if not exists public.box_try (
  id       bigint generated always as identity primary key,
  site_id  text not null references public.site (id) on delete cascade,
  tried_at timestamptz not null default now()
);
create index if not exists box_try_tried on public.box_try (site_id, tried_at);
-- Who tried is deliberately not kept.
alter table public.box_try enable row level security;
revoke all on public.box_try from public, anon, authenticated;

create or replace function public.box_try_allow(p_site text, p_secret text)
returns boolean
language plpgsql
security definer
set search_path = public, extensions, pg_temp
as $$
begin
  perform public.vg_check_secret(p_site, p_secret);                -- a wrong secret is 401
  perform pg_advisory_xact_lock(hashtext('box_try:' || p_site));   -- count and insert are one step
  delete from public.box_try where site_id = p_site and tried_at < now() - interval '1 day';
  if (select count(*) from public.box_try
      where site_id = p_site and tried_at > now() - interval '1 hour') >= 60
     or (select count(*) from public.box_try where site_id = p_site) >= 300 then
    raise exception 'Too many sign-ins were tried. Try again later.' using errcode = 'PT429';
  end if;
  insert into public.box_try (site_id) values (p_site);
  return true;
end;
$$;

revoke all on function public.box_try_allow(text, text) from public;
grant execute on function public.box_try_allow(text, text) to anon, authenticated;

-- 2. The website's own "Forgot password?" says plainly when an email has no account (the owner's
--    choice). Answers true or false, and null after 120 questions in an hour from everybody
--    together, so it is no way to go through a long list; the page then says "if it has an account".
create table if not exists public.account_ask (
  id       bigint generated always as identity primary key,
  asked_at timestamptz not null default now()
);
alter table public.account_ask enable row level security;
revoke all on public.account_ask from public, anon, authenticated;

create or replace function public.has_account(p_email text)
returns boolean
language plpgsql
security definer
set search_path = public, extensions, pg_temp
as $$
begin
  perform pg_advisory_xact_lock(hashtext('account_ask'));
  delete from public.account_ask where asked_at < now() - interval '1 hour';
  if (select count(*) from public.account_ask) >= 120 then
    return null;
  end if;
  insert into public.account_ask default values;
  return exists (select 1 from auth.users u where lower(u.email) = lower(trim(coalesce(p_email, ''))));
end;
$$;

revoke all on function public.has_account(text) from public;
grant execute on function public.has_account(text) to anon, authenticated;
