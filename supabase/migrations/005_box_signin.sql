-- 005_box_signin.sql  (spec 047)
-- "Continue with Google / GitHub" inside a VG box's own sign-in page. The person signs in on the
-- website and is sent back to the box. WHERE they are sent is the dangerous part: the box says its
-- own address here, with its secret, and only somebody assigned to that box is told it. So a link
-- somebody made up can never have a sign-in sent to an address of their choosing.
-- Safe to paste more than once. Paste 001 and 002 first. No secret is in this file.

create table if not exists public.box_signin (
  id      text primary key,
  site_id text not null references public.site (id) on delete cascade,
  back    text not null,
  made_at timestamptz not null default now()
);
create index if not exists box_signin_made on public.box_signin (made_at);
alter table public.box_signin enable row level security;
revoke all on public.box_signin from public, anon, authenticated;

-- 1. The box: "somebody here wants to sign in; send them back to this address."
create or replace function public.signin_open(p_site text, p_secret text, p_id text, p_back text)
returns boolean
language plpgsql
security definer
set search_path = public, extensions, pg_temp
as $$
begin
  perform public.vg_check_secret(p_site, p_secret);      -- a wrong secret is 401
  -- A box lives on a home network or is reached through our own site, nowhere else. Checked here
  -- too, not only in the box: whoever holds a box holds its secret and could ask by hand.
  if coalesce(p_id, '') !~ '^[0-9a-f]{32}$'
     or coalesce(p_back, '') !~ ('^(https://www\.vision-guard\.org/(console|app)/'
        || '|https?://(localhost|[a-z0-9_-]*[a-z_][a-z0-9_-]*(\.local)?'
        || '|(127|10)(\.[0-9]{1,3}){3}|192\.168(\.[0-9]{1,3}){2}'
        || '|172\.(1[6-9]|2[0-9]|3[01])(\.[0-9]{1,3}){2}'
        || '|100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])(\.[0-9]{1,3}){2}'
        || ')(:[0-9]{1,5})?/[A-Za-z0-9/_.-]*)$')
     or length(p_back) > 200 then
    raise exception 'That request is not right.';
  end if;
  delete from public.box_signin where made_at < now() - interval '10 minutes';
  if (select count(*) from public.box_signin where site_id = p_site) >= 200 then
    raise exception 'Too many sign-ins were started. Try again later.' using errcode = 'PT429';
  end if;
  insert into public.box_signin (id, site_id, back) values (p_id, p_site, p_back);
  return true;
end;
$$;

-- 2. The website, with the person's own token: the address to go back to. Null when it is old,
--    already used, or of a site this person is not assigned to. Works once.
create or replace function public.signin_back(p_id text)
returns text
language plpgsql
security definer
set search_path = public, extensions, pg_temp
as $$
declare
  found text;
begin
  delete from public.box_signin b
   where b.id = p_id
     and b.made_at > now() - interval '10 minutes'
     and (coalesce(auth.jwt() -> 'app_metadata' ->> 'vg_super', '') = 'true'
          or exists (select 1 from public.assignment a
                      where a.user_id = auth.uid() and a.site_id = b.site_id))
  returning b.back into found;
  return found;
end;
$$;

revoke all on function public.signin_open(text, text, text, text) from public;
grant execute on function public.signin_open(text, text, text, text) to anon, authenticated;
revoke all on function public.signin_back(text) from public, anon;
grant execute on function public.signin_back(text) to authenticated;
