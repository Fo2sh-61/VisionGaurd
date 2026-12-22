-- 004_box_mail.sql  (spec 046)
-- May this box have one more password email sent for it? Called by the Edge Function
-- `box-mail` with the box's own site name and secret, before it sends anything.
-- Safe to paste more than once. Paste 001 and 002 first. No secret is in this file.

create table if not exists public.box_mail (
  id      bigint generated always as identity primary key,
  site_id text not null references public.site (id) on delete cascade,
  sent_at timestamptz not null default now()
);
create index if not exists box_mail_sent on public.box_mail (sent_at);
-- Who the email went to is deliberately not kept.
alter table public.box_mail enable row level security;
revoke all on public.box_mail from public, anon, authenticated;

create or replace function public.box_mail_allow(p_site text, p_secret text)
returns boolean
language plpgsql
security definer
set search_path = public, extensions, pg_temp
as $$
begin
  perform public.vg_check_secret(p_site, p_secret);      -- a wrong secret is 401
  perform pg_advisory_xact_lock(hashtext('box_mail'));   -- count and insert are one step
  delete from public.box_mail where sent_at < now() - interval '2 days';
  if (select count(*) from public.box_mail
      where site_id = p_site and sent_at > now() - interval '1 hour') >= 10
     or (select count(*) from public.box_mail
         where site_id = p_site and sent_at > now() - interval '1 day') >= 30
     or (select count(*) from public.box_mail
         where sent_at > now() - interval '1 day') >= 300 then
    raise exception 'Too many emails were sent. Try again later.' using errcode = 'PT429';
  end if;
  insert into public.box_mail (site_id) values (p_site);
  return true;
end;
$$;

revoke all on function public.box_mail_allow(text, text) from public;
grant execute on function public.box_mail_allow(text, text) to anon, authenticated;
