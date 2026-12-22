# supabase/ — the database part of unified accounts (spec 035)

These are plain SQL files. You paste them into the project's **SQL Editor**. Nothing here
is run automatically, and **no file contains a secret** (a site's secret is stored only as a
hash; the test file uses a made-up secret that exists for a moment and is rolled back).

## Steps (slice 1)

1. Open the Supabase project, then **SQL Editor**, then **New query**.
2. Paste `migrations/001_tables.sql`. Run. (Creates the tables, turns row security on.)
3. Paste `migrations/002_functions.sql`. Run. (Creates `report`, `site_accounts`, `my_site`,
   `owner_sites`, two private helpers and the `site_state` view.)
4. Paste `verify.sql`. Run. It only reads. Every row must say **PASS**; any **FAIL** is listed first.
5. Optional but recommended: paste `tests.sql`. Run. It makes a test site and test people,
   checks good and bad cases, then rolls everything back. Reaching the last line
   `ALL TESTS PASSED` means all good. A failure stops with an error that lists what failed.

Each of 001 and 002 can be pasted again later; they replace rather than duplicate.

## What each file does

| File | What |
|---|---|
| `migrations/001_tables.sql` | Tables `site`, `assignment`, `alert_recipient`, `site_status`, `outage`, `audit`. Row security on for all. The only thing a signed-in person can read directly is their own `assignment` row. `anon` gets nothing. The owner's secret key and the SQL editor bypass row security. |
| `migrations/002_functions.sql` | The four functions of `specs/035-unified-accounts-supabase/contracts/supabase.md`, and the 5-minute rule (online / offline / never) in one view. |
| `migrations/003_outages.sql` | **Slice 2 only. Do not paste for slice 1.** `check_outages()` plus the commented-out `pg_cron` line. |
| `migrations/004_box_mail.sql` | Spec 046. Limits for password emails, used by the function below. Paste after 001 and 002. |
| `migrations/005_box_signin.sql` | Spec 047. Google / GitHub from a box: which address a person may be sent back to. Paste after 001 and 002. |
| `migrations/006_box_try.sql` | Spec 049. Limits for website passwords typed at a box, and `has_account` for "Forgot password?". Paste after 001 and 002. |
| `functions/box-mail/index.ts` | Specs 046, 049. Edge Function that sends password emails for every box, and checks a website password typed at one. Verify JWT **off**; secret `RESEND_API_KEY` (from `no-reply@vision-guard.org`), or `GMAIL_USER` and `GMAIL_APP_PASSWORD`. |
| `verify.sql` | Read-only check: tables, row security, the single policy, function types, who may do what. |
| `tests.sql` | Good and bad cases, run inside a transaction that ends in `rollback`. |

## Good to know

- A wrong site secret answers HTTP **401**; a body with wrong keys or shapes answers **400**
  with a plain sentence the box can show.
- `my_site()` is called with the person's own access token; `owner_sites()` works only when
  the token has `app_metadata.vg_super = true` (settable only with the secret key).
- The "online" rule is one place: the `site_state` view (last report younger than 5 minutes).
- The secret key is never needed for these files.
