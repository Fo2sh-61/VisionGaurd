-- 002_functions.sql  (spec 035, tasks T003 + the 5-minute rule of T015)
-- The four functions the box, the website and the owner call, plus two private helpers
-- and a read-only view that holds the "online / offline / never" rule.
-- Safe to paste more than once. Paste 001_tables.sql first.
--
-- Every function is SECURITY DEFINER with a fixed search_path (pg_temp last, so nobody can
-- shadow a table with a temporary one) and every table is written as public.<name>.
-- HTTP answers through PostgREST: a plain `raise exception` is 400 with {"message": ...};
-- errcode PT401 / PT403 give 401 / 403 (PostgREST custom status codes).

-- ---------------------------------------------------------------------------------------
-- The 5-minute rule. One place only. online = last report younger than 5 minutes.
-- The view has no grant to anon / authenticated; only the functions below read it.
-- ---------------------------------------------------------------------------------------
create or replace view public.site_state
  with (security_invoker = true) as
select
  s.id                               as site_id,
  s.name                             as name,
  case
    when st.received_at is null                          then 'never'
    when st.received_at > now() - interval '5 minutes'   then 'online'
    else 'offline'
  end                                as state,
  case
    when st.received_at is null                          then null
    when st.received_at > now() - interval '5 minutes'
      then coalesce((select max(o.back_at) from public.outage o where o.site_id = s.id), s.created_at)
    else st.received_at                -- offline: the last time we heard from it
  end                                as since,
  st.received_at                     as as_of,
  nullif(st.body -> 'relay' ->> 'url', '')         as relay_url,
  nullif(st.body -> 'relay' ->> 'fingerprint', '') as fingerprint
from public.site s
left join public.site_status st on st.site_id = s.id;

revoke all on public.site_state from public, anon, authenticated;

-- ---------------------------------------------------------------------------------------
-- Private helper: is this site's secret right?  Same answer for "no such site" and
-- "wrong secret". Both sides are hashed again before comparing, so the comparison does
-- not leak where the first difference is.
-- ---------------------------------------------------------------------------------------
create or replace function public.vg_check_secret(p_site text, p_secret text)
returns void
language plpgsql
security definer
set search_path = public, extensions, pg_temp
as $$
declare
  stored text;
  given  text;
begin
  select s.secret_hash into stored from public.site s where s.id = p_site;
  given := encode(extensions.digest(coalesce(p_secret, ''), 'sha256'), 'hex');
  if stored is null
     or extensions.digest(stored, 'sha256') <> extensions.digest(given, 'sha256') then
    raise exception 'The site name or its secret is not right.' using errcode = 'PT401';
  end if;
end;
$$;

-- ---------------------------------------------------------------------------------------
-- Private helper: the shape of a report. A port of check_report in directory/vgdir/app.py.
-- Returns normally, or raises a plain sentence (HTTP 400).
-- ---------------------------------------------------------------------------------------
create or replace function public.vg_check_report(b jsonb)
returns void
language plpgsql
immutable
set search_path = public, extensions, pg_temp
as $$
declare
  k        text;
  have     text[];
  extra    text[];
  missing  text[];
  lic      jsonb;
  cams     jsonb;
  rel      jsonb;
  allowed  text[] := array['cameras','licence','relay','serial','site_name','v','version'];
  v        jsonb;
begin
  if b is null or jsonb_typeof(b) <> 'object' then
    raise exception 'The report must be a JSON object.';
  end if;

  select coalesce(array_agg(x order by x), '{}') into have from jsonb_object_keys(b) as x;
  select coalesce(array_agg(x order by x), '{}') into extra   from unnest(have) x where not (x = any (allowed));
  select coalesce(array_agg(x order by x), '{}') into missing from unnest(allowed) x where not (x = any (have));
  if cardinality(extra) > 0 then
    raise exception 'The report has keys that are not allowed: %.', array_to_string(extra, ', ');
  end if;
  if cardinality(missing) > 0 then
    raise exception 'The report is missing keys: %.', array_to_string(missing, ', ');
  end if;

  -- v must be the whole number 1 (not true, not 1.0, not "1").
  if jsonb_typeof(b -> 'v') <> 'number' or (b -> 'v')::text <> '1' then
    raise exception 'Unknown report version.';
  end if;

  foreach k in array array['site_name', 'serial', 'version'] loop
    v := b -> k;
    if jsonb_typeof(v) not in ('string', 'null') then
      raise exception '''%'' must be text.', k;
    end if;
    if jsonb_typeof(v) = 'string' and length(v #>> '{}') > 200 then
      raise exception '''%'' is too long.', k;
    end if;
  end loop;

  -- licence: null (the box could not read it) or exactly plan, state, valid_until.
  lic := b -> 'licence';
  if jsonb_typeof(lic) <> 'null' then
    if jsonb_typeof(lic) <> 'object'
       or (select coalesce(array_agg(x order by x), '{}') from jsonb_object_keys(lic) x)
          <> array['plan', 'state', 'valid_until'] then
      raise exception '''licence'' must have exactly plan, state and valid_until.';
    end if;
    if jsonb_typeof(lic -> 'plan') not in ('string', 'null') then
      raise exception '''licence.plan'' must be text or null.';
    end if;
    if jsonb_typeof(lic -> 'state') not in ('string', 'null') then
      raise exception '''licence.state'' must be text or null.';
    end if;
    if jsonb_typeof(lic -> 'valid_until') <> 'null' then
      begin
        if jsonb_typeof(lic -> 'valid_until') <> 'string'
           or (lic ->> 'valid_until') !~ '^\d{4}-\d{2}-\d{2}$' then
          raise exception 'bad';
        end if;
        perform (lic ->> 'valid_until')::date;
      exception when others then
        raise exception '''licence.valid_until'' must be a date (YYYY-MM-DD).';
      end;
    end if;
  end if;

  -- cameras: null or exactly configured, down, reason.
  cams := b -> 'cameras';
  if jsonb_typeof(cams) <> 'null' then
    if jsonb_typeof(cams) <> 'object'
       or (select coalesce(array_agg(x order by x), '{}') from jsonb_object_keys(cams) x)
          <> array['configured', 'down', 'reason'] then
      raise exception '''cameras'' must have exactly configured, down and reason.';
    end if;
    foreach k in array array['configured', 'down'] loop
      v := cams -> k;
      if jsonb_typeof(v) <> 'null'
         and (jsonb_typeof(v) <> 'number' or v::text !~ '^[0-9]+$') then
        raise exception '''cameras.%'' must be a whole number or null.', k;
      end if;
    end loop;
    if jsonb_typeof(cams -> 'configured') = 'null' then
      raise exception '''cameras.configured'' must be a whole number.';
    end if;
    if jsonb_typeof(cams -> 'reason') not in ('string', 'null') then
      raise exception '''cameras.reason'' must be text or null.';
    end if;
    if jsonb_typeof(cams -> 'down') = 'null'
       and coalesce(cams ->> 'reason', '') = '' then
      raise exception '''cameras.down'' is null, so ''cameras.reason'' must say why.';
    end if;
  end if;

  -- relay: null (relay off) or exactly url and fingerprint, both non-empty text.
  rel := b -> 'relay';
  if jsonb_typeof(rel) <> 'null' then
    if jsonb_typeof(rel) <> 'object'
       or (select coalesce(array_agg(x order by x), '{}') from jsonb_object_keys(rel) x)
          <> array['fingerprint', 'url'] then
      raise exception '''relay'' must be null or have exactly url and fingerprint.';
    end if;
    if jsonb_typeof(rel -> 'url') <> 'string' or jsonb_typeof(rel -> 'fingerprint') <> 'string'
       or (rel ->> 'url') = '' or (rel ->> 'fingerprint') = '' then
      raise exception '''relay.url'' and ''relay.fingerprint'' must be text.';
    end if;
  end if;
end;
$$;

-- ---------------------------------------------------------------------------------------
-- 1. report: the box says "I am here, this is how I am". Returns nothing (HTTP 204).
-- ---------------------------------------------------------------------------------------
create or replace function public.report(p_site text, p_secret text, p_body jsonb)
returns void
language plpgsql
security definer
set search_path = public, extensions, pg_temp
as $$
begin
  perform public.vg_check_secret(p_site, p_secret);   -- 401 first: say nothing about the body
  perform public.vg_check_report(p_body);             -- 400 with a plain sentence
  insert into public.site_status (site_id, received_at, body)
  values (p_site, now(), p_body)
  on conflict (site_id) do update
    set received_at = excluded.received_at, body = excluded.body;
end;
$$;

-- ---------------------------------------------------------------------------------------
-- 2. site_accounts: the people assigned to ONE site, for the box to copy (slice 3).
--    password_hash is the Auth hash, handed only to the site that owns the person.
-- ---------------------------------------------------------------------------------------
create or replace function public.site_accounts(p_site text, p_secret text)
returns table (email text, name text, role text, password_hash text)
language plpgsql
security definer
set search_path = public, extensions, pg_temp
as $$
begin
  perform public.vg_check_secret(p_site, p_secret);
  return query
    select u.email::text,
           -- email sign-up: name; Google: name / full_name; GitHub: user_name when name is empty
           coalesce(nullif(u.raw_user_meta_data ->> 'name', ''),
                    nullif(u.raw_user_meta_data ->> 'full_name', ''),
                    u.raw_user_meta_data ->> 'user_name', '')::text,
           a.role::text,
           nullif(u.encrypted_password, '')::text   -- null for a Google / GitHub account: no password to check offline
    from public.assignment a
    join auth.users u on u.id = a.user_id
    where a.site_id = p_site
    order by u.email;
end;
$$;

-- ---------------------------------------------------------------------------------------
-- 3. my_site: the signed-in person's own site and whether it is online.
--    Zero rows for an unassigned person (or no token).
-- ---------------------------------------------------------------------------------------
create or replace function public.my_site()
returns table (site_id text, name text, role text, state text, since timestamptz,
               as_of timestamptz, relay_url text, fingerprint text)
language sql
stable
security definer
set search_path = public, extensions, pg_temp
as $$
  select r.site_id, r.name, a.role, r.state, r.since, r.as_of, r.relay_url, r.fingerprint
  from public.assignment a
  join public.site_state r on r.site_id = a.site_id
  where a.user_id = auth.uid();
$$;

-- ---------------------------------------------------------------------------------------
-- 4. owner_sites: every site. Only a token whose app_metadata.vg_super is true.
-- ---------------------------------------------------------------------------------------
create or replace function public.owner_sites()
returns table (site_id text, name text, role text, state text, since timestamptz,
               as_of timestamptz, relay_url text, fingerprint text)
language plpgsql
stable
security definer
set search_path = public, extensions, pg_temp
as $$
begin
  if coalesce(auth.jwt() -> 'app_metadata' ->> 'vg_super', '') <> 'true' then
    raise exception 'Only the owner can list every site.' using errcode = 'PT403';
  end if;
  return query
    select r.site_id, r.name, 'admin'::text, r.state, r.since, r.as_of, r.relay_url, r.fingerprint
    from public.site_state r
    order by r.name;
end;
$$;

-- ---------------------------------------------------------------------------------------
-- Who may call what.
-- ---------------------------------------------------------------------------------------
revoke all on function public.vg_check_secret(text, text) from public, anon, authenticated;
revoke all on function public.vg_check_report(jsonb)      from public, anon, authenticated;

revoke all on function public.report(text, text, jsonb)       from public;
revoke all on function public.site_accounts(text, text)       from public;
revoke all on function public.my_site()                       from public;
revoke all on function public.owner_sites()                   from public;
grant execute on function public.report(text, text, jsonb)    to anon, authenticated;
grant execute on function public.site_accounts(text, text)    to anon, authenticated;
grant execute on function public.my_site()                    to anon, authenticated;
grant execute on function public.owner_sites()                to anon, authenticated;
