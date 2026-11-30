-- tests.sql  (spec 035)  Paste the WHOLE file into the SQL Editor and run it once.
--
-- It builds a throw-away site and three throw-away people, checks that the right things
-- work and the wrong things are refused, then ROLLS EVERYTHING BACK. Nothing is kept.
-- Run 001 and 002 first. It uses no real secret (the test secret below is made up and
-- only ever lives inside this transaction).
--
-- How to read it:
--   * every check prints  PASS: ...  or  FAIL: ...  as a notice (Messages / Notices panel);
--   * if ANY check fails, the script stops with an ERROR that lists them;
--   * if you reach the last line, "ALL TESTS PASSED", everything was fine.

begin;

-- Helpers (temporary: they disappear with the transaction) ------------------------------
create temp table vg_results (name text, ok boolean, got text, want text);

-- Run one statement that returns ONE text value, as role `p_role` (null = stay as is) with
-- the JWT claims `p_claims`. Returns the value, or 'ERROR[sqlstate]: message'.
create function pg_temp.vg_run(p_role text, p_claims text, p_sql text) returns text
language plpgsql as $$
declare r text;
begin
  perform set_config('request.jwt.claims', coalesce(p_claims, ''), true);
  if p_role is not null then execute format('set local role %I', p_role); end if;
  begin
    execute p_sql into r;
  exception when others then
    r := 'ERROR[' || sqlstate || ']: ' || sqlerrm;
  end;
  reset role;
  perform set_config('request.jwt.claims', '', true);
  return coalesce(r, '<null>');
end $$;

create function pg_temp.vg_expect(p_name text, p_got text, p_want_like text) returns void
language plpgsql as $$
begin
  insert into pg_temp.vg_results values (p_name, p_got like p_want_like, p_got, p_want_like);
  if p_got like p_want_like then
    raise notice 'PASS: %', p_name;
  else
    raise notice 'FAIL: %   (got: %   wanted like: %)', p_name, p_got, p_want_like;
  end if;
end $$;

-- Test data ------------------------------------------------------------------------------
-- Test secret: made up, lives only in this transaction.
insert into public.site (id, name, secret_hash) values
  ('zz_test',  'ZZ Test site',  encode(extensions.digest('zz-test-secret-0123456789abcdef', 'sha256'), 'hex')),
  ('zz_empty', 'ZZ Silent site', encode(extensions.digest('zz-other-secret-0123456789abcdef', 'sha256'), 'hex'));

insert into auth.users (id, email, encrypted_password, raw_user_meta_data) values
  ('00000000-0000-4000-8000-0000000000a1', 'zz-admin@example.test',  'hash-of-a1', '{"name":"ZZ Admin"}'),
  ('00000000-0000-4000-8000-0000000000a2', 'zz-nobody@example.test', 'hash-of-a2', '{"name":"ZZ Nobody"}'),
  ('00000000-0000-4000-8000-0000000000a3', 'zz-it@example.test',     'hash-of-a3', '{"name":"ZZ IT"}');

insert into public.assignment (user_id, site_id, role) values
  ('00000000-0000-4000-8000-0000000000a1', 'zz_test',  'admin'),
  ('00000000-0000-4000-8000-0000000000a3', 'zz_empty', 'it');

-- 1. report: secret and shape ------------------------------------------------------------
select pg_temp.vg_expect('report: a good body is accepted',
  pg_temp.vg_run('anon', null, $q$ select public.report('zz_test', 'zz-test-secret-0123456789abcdef', '{
    "v":1,"site_name":"Gate house","serial":"VG-TEST-0001","version":"0.1.0+abc",
    "licence":{"plan":"pro","state":"active","valid_until":"2027-06-30"},
    "cameras":{"configured":12,"down":1,"reason":null},
    "relay":{"url":"https://t.example","fingerprint":"ab12"}}'::jsonb)::text $q$), '');

select pg_temp.vg_expect('report: it was stored (one row)',
  pg_temp.vg_run(null, null, $q$ select count(*)::text from public.site_status where site_id = 'zz_test' $q$), '1');

select pg_temp.vg_expect('report: a second good report replaces, not adds',
  pg_temp.vg_run('anon', null, $q$ select public.report('zz_test', 'zz-test-secret-0123456789abcdef', '{
    "v":1,"site_name":"Gate house","serial":"VG-TEST-0001","version":"0.1.0+abc",
    "licence":{"plan":"pro","state":"active","valid_until":"2027-06-30"},
    "cameras":{"configured":12,"down":1,"reason":null},
    "relay":{"url":"https://t.example","fingerprint":"ab12"}}'::jsonb)::text $q$), '');
select pg_temp.vg_expect('report: still one row',
  pg_temp.vg_run(null, null, $q$ select count(*)::text from public.site_status where site_id = 'zz_test' $q$), '1');

select pg_temp.vg_expect('report: an extra key is refused with a sentence',
  pg_temp.vg_run('anon', null, $q$ select public.report('zz_test', 'zz-test-secret-0123456789abcdef', '{
    "v":1,"site_name":"x","serial":"x","version":"x","licence":null,"cameras":null,"relay":null,
    "cameras_names":["lobby"]}'::jsonb)::text $q$), 'ERROR[P0001]: The report has keys that are not allowed: cameras_names.');

select pg_temp.vg_expect('report: a missing key is refused',
  pg_temp.vg_run('anon', null, $q$ select public.report('zz_test', 'zz-test-secret-0123456789abcdef', '{
    "v":1,"site_name":"x","serial":"x","version":"x","licence":null,"cameras":null}'::jsonb)::text $q$), 'ERROR%missing keys: relay.');

select pg_temp.vg_expect('report: a body that is not an object is refused',
  pg_temp.vg_run('anon', null, $q$ select public.report('zz_test', 'zz-test-secret-0123456789abcdef', '[1,2]'::jsonb)::text $q$), 'ERROR%must be a JSON object.');

select pg_temp.vg_expect('report: wrong secret is refused (401)',
  pg_temp.vg_run('anon', null, $q$ select public.report('zz_test', 'not-the-secret', '{
    "v":1,"site_name":"x","serial":"x","version":"x","licence":null,"cameras":null,"relay":null}'::jsonb)::text $q$), 'ERROR[PT401]%');

select pg_temp.vg_expect('report: another site''s secret is refused',
  pg_temp.vg_run('anon', null, $q$ select public.report('zz_test', 'zz-other-secret-0123456789abcdef', '{
    "v":1,"site_name":"x","serial":"x","version":"x","licence":null,"cameras":null,"relay":null}'::jsonb)::text $q$), 'ERROR[PT401]%');

select pg_temp.vg_expect('report: unknown site is refused the same way',
  pg_temp.vg_run('anon', null, $q$ select public.report('zz_nope', 'whatever', '{
    "v":1,"site_name":"x","serial":"x","version":"x","licence":null,"cameras":null,"relay":null}'::jsonb)::text $q$), 'ERROR[PT401]%');

select pg_temp.vg_expect('report: null secret is refused',
  pg_temp.vg_run('anon', null, $q$ select public.report('zz_test', null, '{
    "v":1,"site_name":"x","serial":"x","version":"x","licence":null,"cameras":null,"relay":null}'::jsonb)::text $q$), 'ERROR[PT401]%');

select pg_temp.vg_expect('report: licence with plan null is accepted (unknown licence is not Free)',
  pg_temp.vg_run('anon', null, $q$ select public.report('zz_empty', 'zz-other-secret-0123456789abcdef', '{
    "v":1,"site_name":"x","serial":null,"version":null,
    "licence":{"plan":null,"state":null,"valid_until":null},
    "cameras":{"configured":3,"down":null,"reason":"The camera system did not start."},
    "relay":null}'::jsonb)::text $q$), '');

select pg_temp.vg_expect('report: cameras.down null without a reason is refused',
  pg_temp.vg_run('anon', null, $q$ select public.report('zz_test', 'zz-test-secret-0123456789abcdef', '{
    "v":1,"site_name":"x","serial":"x","version":"x","licence":null,
    "cameras":{"configured":3,"down":null,"reason":null},"relay":null}'::jsonb)::text $q$), 'ERROR%must say why.');

select pg_temp.vg_expect('report: licence with an extra key is refused',
  pg_temp.vg_run('anon', null, $q$ select public.report('zz_test', 'zz-test-secret-0123456789abcdef', '{
    "v":1,"site_name":"x","serial":"x","version":"x",
    "licence":{"plan":"pro","state":"active","valid_until":null,"key":"abc"},
    "cameras":null,"relay":null}'::jsonb)::text $q$), 'ERROR%licence%exactly plan, state and valid_until.');

select pg_temp.vg_expect('report: a bad date is refused',
  pg_temp.vg_run('anon', null, $q$ select public.report('zz_test', 'zz-test-secret-0123456789abcdef', '{
    "v":1,"site_name":"x","serial":"x","version":"x",
    "licence":{"plan":"pro","state":"active","valid_until":"2027-13-45"},
    "cameras":null,"relay":null}'::jsonb)::text $q$), 'ERROR%valid_until%date%');

select pg_temp.vg_expect('report: negative camera count is refused',
  pg_temp.vg_run('anon', null, $q$ select public.report('zz_test', 'zz-test-secret-0123456789abcdef', '{
    "v":1,"site_name":"x","serial":"x","version":"x","licence":null,
    "cameras":{"configured":-1,"down":0,"reason":null},"relay":null}'::jsonb)::text $q$), 'ERROR%whole number%');

select pg_temp.vg_expect('report: relay with an empty url is refused',
  pg_temp.vg_run('anon', null, $q$ select public.report('zz_test', 'zz-test-secret-0123456789abcdef', '{
    "v":1,"site_name":"x","serial":"x","version":"x","licence":null,"cameras":null,
    "relay":{"url":"","fingerprint":"ab"}}'::jsonb)::text $q$), 'ERROR%relay.url%');

select pg_temp.vg_expect('report: v = true is refused',
  pg_temp.vg_run('anon', null, $q$ select public.report('zz_test', 'zz-test-secret-0123456789abcdef', '{
    "v":true,"site_name":"x","serial":"x","version":"x","licence":null,"cameras":null,"relay":null}'::jsonb)::text $q$), 'ERROR%Unknown report version.');

select pg_temp.vg_expect('report: refused bodies left the stored report untouched',
  pg_temp.vg_run(null, null, $q$ select (body->>'serial') from public.site_status where site_id = 'zz_test' $q$), 'VG-TEST-0001');

-- 2. my_site ------------------------------------------------------------------------------
select pg_temp.vg_expect('my_site: the assigned admin sees the right row, online, with the relay',
  pg_temp.vg_run('authenticated',
    '{"sub":"00000000-0000-4000-8000-0000000000a1","role":"authenticated","app_metadata":{"vg_site":"zz_test","vg_role":"admin"}}',
    $q$ select site_id || '|' || name || '|' || role || '|' || state || '|' || relay_url || '|' || fingerprint from public.my_site() $q$),
  'zz_test|ZZ Test site|admin|online|https://t.example|ab12');

select pg_temp.vg_expect('my_site: a person with no assignment gets no rows',
  pg_temp.vg_run('authenticated',
    '{"sub":"00000000-0000-4000-8000-0000000000a2","role":"authenticated"}',
    $q$ select count(*)::text from public.my_site() $q$), '0');

select pg_temp.vg_expect('my_site: no token at all gets no rows',
  pg_temp.vg_run('anon', null, $q$ select count(*)::text from public.my_site() $q$), '0');

select pg_temp.vg_expect('my_site: a box that has reported but has no relay shows no address',
  pg_temp.vg_run('authenticated',
    '{"sub":"00000000-0000-4000-8000-0000000000a3","role":"authenticated"}',
    $q$ select state || '|' || coalesce(relay_url, 'none') from public.my_site() $q$), 'online|none');

-- age the report of zz_test by 10 minutes: offline
update public.site_status set received_at = now() - interval '10 minutes' where site_id = 'zz_test';
select pg_temp.vg_expect('my_site: silent for 10 minutes reads offline',
  pg_temp.vg_run('authenticated',
    '{"sub":"00000000-0000-4000-8000-0000000000a1","role":"authenticated"}',
    $q$ select state from public.my_site() $q$), 'offline');

update public.site_status set received_at = now() - interval '4 minutes' where site_id = 'zz_test';
select pg_temp.vg_expect('my_site: silent for 4 minutes still reads online',
  pg_temp.vg_run('authenticated',
    '{"sub":"00000000-0000-4000-8000-0000000000a1","role":"authenticated"}',
    $q$ select state from public.my_site() $q$), 'online');

delete from public.site_status where site_id = 'zz_empty';
select pg_temp.vg_expect('my_site: a site that never reported reads never',
  pg_temp.vg_run('authenticated',
    '{"sub":"00000000-0000-4000-8000-0000000000a3","role":"authenticated"}',
    $q$ select state || '|' || coalesce(since::text, 'no-since') from public.my_site() $q$), 'never|no-since');

-- 3. owner_sites --------------------------------------------------------------------------
select pg_temp.vg_expect('owner_sites: refused for a normal signed-in person (403)',
  pg_temp.vg_run('authenticated',
    '{"sub":"00000000-0000-4000-8000-0000000000a1","role":"authenticated","app_metadata":{"vg_site":"zz_test","vg_role":"admin","vg_super":false}}',
    $q$ select count(*)::text from public.owner_sites() $q$), 'ERROR[PT403]%');

select pg_temp.vg_expect('owner_sites: refused when vg_super is only in user_metadata',
  pg_temp.vg_run('authenticated',
    '{"sub":"00000000-0000-4000-8000-0000000000a1","role":"authenticated","user_metadata":{"vg_super":true}}',
    $q$ select count(*)::text from public.owner_sites() $q$), 'ERROR[PT403]%');

select pg_temp.vg_expect('owner_sites: refused with no token',
  pg_temp.vg_run('anon', null, $q$ select count(*)::text from public.owner_sites() $q$), 'ERROR[PT403]%');

select pg_temp.vg_expect('owner_sites: the owner sees every site',
  pg_temp.vg_run('authenticated',
    '{"sub":"00000000-0000-4000-8000-0000000000a2","role":"authenticated","app_metadata":{"vg_super":true}}',
    $q$ select count(*) filter (where site_id like 'zz\_%')::text from public.owner_sites() $q$), '2');

-- 4. site_accounts -----------------------------------------------------------------------
select pg_temp.vg_expect('site_accounts: the right secret returns that site''s people only',
  pg_temp.vg_run('anon', null,
    $q$ select string_agg(email || '|' || name || '|' || role || '|' || password_hash, ';') from public.site_accounts('zz_test', 'zz-test-secret-0123456789abcdef') $q$),
  'zz-admin@example.test|ZZ Admin|admin|hash-of-a1');

select pg_temp.vg_expect('site_accounts: the wrong secret is refused',
  pg_temp.vg_run('anon', null, $q$ select count(*)::text from public.site_accounts('zz_test', 'zz-other-secret-0123456789abcdef') $q$), 'ERROR[PT401]%');

-- 5. direct table access ------------------------------------------------------------------
select pg_temp.vg_expect('tables: anon cannot read site',
  pg_temp.vg_run('anon', null, $q$ select count(*)::text from public.site $q$), 'ERROR[42501]%');
select pg_temp.vg_expect('tables: anon cannot read site_status',
  pg_temp.vg_run('anon', null, $q$ select count(*)::text from public.site_status $q$), 'ERROR[42501]%');
select pg_temp.vg_expect('tables: anon cannot read assignment',
  pg_temp.vg_run('anon', null, $q$ select count(*)::text from public.assignment $q$), 'ERROR[42501]%');
select pg_temp.vg_expect('tables: anon cannot write site_status',
  pg_temp.vg_run('anon', null, $q$ with i as (insert into public.site_status(site_id, body) values ('zz_test', '{}') returning 1) select count(*)::text from i $q$), 'ERROR[42501]%');
select pg_temp.vg_expect('tables: a signed-in person cannot read site',
  pg_temp.vg_run('authenticated', '{"sub":"00000000-0000-4000-8000-0000000000a1","role":"authenticated"}',
    $q$ select count(*)::text from public.site $q$), 'ERROR[42501]%');
select pg_temp.vg_expect('tables: a signed-in person cannot read the audit',
  pg_temp.vg_run('authenticated', '{"sub":"00000000-0000-4000-8000-0000000000a1","role":"authenticated"}',
    $q$ select count(*)::text from public.audit $q$), 'ERROR[42501]%');
select pg_temp.vg_expect('tables: a signed-in person sees only their own assignment row (2 exist)',
  pg_temp.vg_run('authenticated', '{"sub":"00000000-0000-4000-8000-0000000000a1","role":"authenticated"}',
    $q$ select count(*)::text from public.assignment $q$), '1');
select pg_temp.vg_expect('tables: an unassigned person sees no assignment row',
  pg_temp.vg_run('authenticated', '{"sub":"00000000-0000-4000-8000-0000000000a2","role":"authenticated"}',
    $q$ select count(*)::text from public.assignment $q$), '0');
select pg_temp.vg_expect('tables: a signed-in person cannot give themselves an assignment',
  pg_temp.vg_run('authenticated', '{"sub":"00000000-0000-4000-8000-0000000000a2","role":"authenticated"}',
    $q$ with i as (insert into public.assignment(user_id, site_id, role) values ('00000000-0000-4000-8000-0000000000a2', 'zz_test', 'admin') returning 1) select count(*)::text from i $q$), 'ERROR[42501]%');
select pg_temp.vg_expect('tables: the private helpers cannot be called by anon',
  pg_temp.vg_run('anon', null, $q$ select public.vg_check_secret('zz_test', 'x')::text $q$), 'ERROR[42501]%');

-- Summary ---------------------------------------------------------------------------------
do $$
declare bad text;
begin
  select string_agg('  - ' || name || '  (got: ' || got || ')', E'\n') into bad
  from pg_temp.vg_results where not ok;
  if bad is not null then
    raise exception E'SOME CHECKS FAILED:\n%', bad;
  end if;
  raise notice 'All % checks passed.', (select count(*) from pg_temp.vg_results);
end $$;

rollback;

select 'ALL TESTS PASSED. Everything was rolled back; nothing was kept.' as result;
