-- verify.sql  (spec 035)  READ-ONLY. Paste in the SQL Editor after 001 and 002.
-- Changes nothing. Every row has a `result` column: PASS or FAIL. All rows must say PASS.

with checks as (

  -- 1. The six tables exist
  select 'table exists: ' || t as what,
         (to_regclass('public.' || t) is not null) as ok
  from unnest(array['site','assignment','alert_recipient','site_status','outage','audit']) t

  union all
  -- 2. Row security is ON for each
  select 'row security on: ' || t,
         coalesce((select c.relrowsecurity from pg_class c
                   where c.oid = to_regclass('public.' || t)), false)
  from unnest(array['site','assignment','alert_recipient','site_status','outage','audit']) t

  union all
  -- 3. anon has no access to any table
  select 'anon cannot select: ' || t,
         not has_table_privilege('anon', 'public.' || t, 'select')
  from unnest(array['site','assignment','alert_recipient','site_status','outage','audit']) t

  union all
  select 'anon cannot insert/update/delete: ' || t,
         not (has_table_privilege('anon', 'public.' || t, 'insert')
           or has_table_privilege('anon', 'public.' || t, 'update')
           or has_table_privilege('anon', 'public.' || t, 'delete'))
  from unnest(array['site','assignment','alert_recipient','site_status','outage','audit']) t

  union all
  -- 4. signed-in people: select on assignment only
  select 'authenticated can select assignment', has_table_privilege('authenticated', 'public.assignment', 'select')
  union all
  select 'authenticated cannot select: ' || t,
         not has_table_privilege('authenticated', 'public.' || t, 'select')
  from unnest(array['site','alert_recipient','site_status','outage','audit']) t
  union all
  select 'authenticated cannot write any table: ' || t,
         not (has_table_privilege('authenticated', 'public.' || t, 'insert')
           or has_table_privilege('authenticated', 'public.' || t, 'update')
           or has_table_privilege('authenticated', 'public.' || t, 'delete'))
  from unnest(array['site','assignment','alert_recipient','site_status','outage','audit']) t

  union all
  -- 5. exactly one policy on the whole project's tables, for select on assignment
  select 'the only policy is select on assignment own row',
         (select count(*) = 1 and bool_and(tablename = 'assignment' and cmd = 'SELECT'
                                           and roles = '{authenticated}')
            from pg_policies where schemaname = 'public')

  union all
  -- 6. the four functions exist, SECURITY DEFINER, fixed search_path
  select 'function ' || f || ' is security definer with search_path',
         exists (select 1 from pg_proc p join pg_namespace n on n.oid = p.pronamespace
                 where n.nspname = 'public' and p.proname = f and p.prosecdef
                   and exists (select 1 from unnest(p.proconfig) c where c like 'search_path=%public%extensions%'))
  from unnest(array['report','site_accounts','my_site','owner_sites']) f

  union all
  -- 7. anon / authenticated may run the four, and not the private helpers
  select 'anon can execute ' || f,
         exists (select 1 from pg_proc p join pg_namespace n on n.oid = p.pronamespace
                 where n.nspname = 'public' and p.proname = f
                   and has_function_privilege('anon', p.oid, 'execute'))
  from unnest(array['report','site_accounts','my_site','owner_sites']) f
  union all
  select 'anon cannot execute private helper ' || f,
         not exists (select 1 from pg_proc p join pg_namespace n on n.oid = p.pronamespace
                     where n.nspname = 'public' and p.proname = f
                       and has_function_privilege('anon', p.oid, 'execute'))
  from unnest(array['vg_check_secret','vg_check_report']) f

  union all
  -- 8. the digest function the secret check needs is reachable
  select 'extensions.digest exists',
         exists (select 1 from pg_proc p join pg_namespace n on n.oid = p.pronamespace
                 where n.nspname = 'extensions' and p.proname = 'digest')

  union all
  -- 9. the state view is closed to anon / authenticated
  select 'view site_state closed to anon and authenticated',
         to_regclass('public.site_state') is not null
         and not has_table_privilege('anon', 'public.site_state', 'select')
         and not has_table_privilege('authenticated', 'public.site_state', 'select')
)
select what, case when ok then 'PASS' else 'FAIL' end as result
from checks
order by (ok), what;   -- FAILs (if any) come first
