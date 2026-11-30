# Implementation Plan: One account for the website and every site

**Branch**: `035-unified-accounts-supabase` (not created) | **Date**: 30 Nov 2026 | **Spec**: [spec.md](spec.md)

**Note**: `setup-plan.ps1` not run (it follows `.specify/feature.json`, left on 032 on purpose). Written by hand.

## Summary

Supabase (free plan, no card) is the **brain**: sign-up, sign-in, who belongs to which site, site status, and the offline timer. zrok stays the **highway**. A person signs up or signs in on vision-guard.org; Supabase hands their browser a **signed token** that may carry a site and a role. Signing in alone changes little and never redirects. If the token carries a site, a **Console** section appears on the website; when the person opens it, the page opens the site's console through the relay and sends that token; the Jetson checks the signature **itself, offline**, and signs the person in. The Jetson also keeps a **synced copy** of its assigned accounts (email, name, role, password hash) so email and password work on site with no internet.

```
 person ──sign up / sign in──▶ vision-guard.org ──▶ Supabase Auth ──token (site and role only if assigned, 1 h)──▶ page
 (no site: the page only shows the name; site assigned: a "Console" section appears)
 person taps Console ──▶ page opens console via zrok relay + token ──▶ Jetson checks the token with Supabase's public key ──▶ signed in
 Jetson ──report every 60 s──▶ Supabase ──timer, 5 min silence──▶ email (owner + ticked people)
 Jetson ◀──sync accounts every 5 min── Supabase            (offline sign-in with the same password)
 owner's developer app (PC only) ──service key──▶ Supabase   (assign site + role, tick alerts, make sites)
```

## Technical Context

**Languages**: SQL (Supabase), TypeScript/HTML+JS (pages, apps), Python 3.11 (engine, developer app server), Deno/TypeScript (one Edge Function for email)
**Dependencies added**: `bcrypt` (engine, to read Supabase's password hashes), `supabase-js` (bundled into the pages, no CDN), Cloudflare Turnstile (free bot check widget)
**Storage**: Supabase Postgres (500 MB free); the box keeps accounts in its existing `app_user` table
**Testing**: pytest (engine, with a fake Supabase), SQL tests run in the Supabase SQL editor by the owner (script provided), `tsc`, page checks in the browser pane
**Constraints**: free, no card; the site works with no internet; token valid 1 h; box sends only whitelisted status fields
**Scale**: a few sites and tens of accounts now; 50,000 monthly users free

## Constitution Check

| Principle | Result |
|---|---|
| III Truthful data | Last-known values labelled; account service down shown in System Health with the reason; waiting page says what it is. |
| IV Security | Role from a signed claim set only by the owner's service key; site checks the signature offline; token 1 h; hashes go only to the assigned site; secrets (service key) stay on the owner's PC. |
| IV Audit | **Owner decision recorded**: owner's visits are not recorded on the site. Open point for the owner: a record only he can read. Every assignment change is logged before it happens. |
| II/Rule 9 | The reporter, the sync and the token check do not depend on the relay or any feature being on. |
| Rule 7 | Account-service trouble is payload in System Health, never a 5xx. |

## Data model (Supabase, schema `public`)

| Table | Fields | Notes |
|---|---|---|
| `site` | `id` text PK, `name`, `secret_hash`, `created_at` | `secret_hash` = hash of the box's report/sync secret |
| `assignment` | `user_id` uuid PK → auth.users, `site_id` → site, `role` (`admin`\|`it`), `assigned_at` | **one site per person** (user_id is the key) |
| `alert_recipient` | `user_id`, `site_id` (PK both) | the people ticked for a site; the owner is always sent |
| `site_status` | `site_id` PK, `received_at` (database clock), `body` jsonb | latest report, whitelist only |
| `outage` | `id`, `site_id`, `since`, `down_sent`, `back_at`, `back_sent` | one open outage per site; makes "one email each" |
| `audit` | `at`, `actor`, `action`, `subject`, `detail` | written **before** a change |

Owner/super: a user whose `app_metadata.vg_super = true` (set only with the service key).

## Contracts

**Token claims** (Supabase access token, signed with a public-key type, ES256): standard `iss`, `aud`, `exp` (1 h), `sub`, `email`, plus `app_metadata`: `vg_site` (text), `vg_role` (`admin`\|`it`), `vg_super` (bool). Set by the developer app through Supabase's admin API when it assigns.

**Functions the box may call** (SQL, `SECURITY DEFINER`, callable with the public key but guarded by the site secret; they never return another site's data):
- `report(site_id, secret, body jsonb)` → stores the status after checking `body` has exactly the report keys of spec 033 (`contracts/report.md`), else raises a plain reason.
- `site_accounts(site_id, secret)` → rows `{email, name, role, password_hash}` for that site's assigned people only.
- `site_link_for_me()` (signed-in user) → `{relay_url, fingerprint, online, since}` of the caller's site; `list_sites_for_owner()` (super only) → all sites.

**Link code** (replaces spec 033's): `vgs1.` + base64url JSON `{ "v":1, "url":"https://<project>.supabase.co", "key":"<public key>", "site":"s1", "secret":"<random>" }`. Pasted once on the box (Settings → Remote access → Website link, as now).

**Box endpoint** `POST /auth/website` now takes `{ "token": "<jwt>" }` (was a ticket). Checks: signature against cached public keys (JWKS), `iss`, `aud`, `exp` (and not more than 1 h ahead), `vg_site` equals this box (or `vg_super`), then finds the local account by email (created from the claims when the sync has not brought it yet) and starts a normal session with the claimed role. Refusals are `200 {refused: words}` as in spec 033's `ticket.md`. A super token starts a session with no record on the site.

**Open address**: `https://www.vision-guard.org/console/#/open?link=<site link>&token=<jwt>` (phone: `/app/`). The fragment is cleaned from the address bar at once (already built in spec 033's Open page; the parameter is renamed `token`).

## Source layout

```text
supabase/migrations/                 NEW  SQL: tables, functions, row rules, pg_cron job (owner pastes into the SQL editor)
supabase/functions/notify/           NEW  Edge Function: sends the email through Gmail SMTP
website/account/ + site header      NEW  sign-up and sign-in (EN + AR) inside the normal site; name and initial in the header; a "Console" section shown only to assigned people and the owner; words in one file
engine/vg/remote/supabase_link.py    NEW  link code, reporter sender, account sync, public-key cache
engine/vg/remote/jwt_check.py        NEW  ES256 token check (replaces ticket.py for /auth/website)
engine/vg/auth/passwords.py          ADD  verify bcrypt hashes (no rehash)
engine/vg/api/app.py, schemas.py     ADD  /auth/website takes a token; Website link status words
engine/tools/dev_console.py + web/src/devconsole/   ADD  "Accounts" section (list, assign, ticks, make site); service key kept on the PC
web/, mobile/                        ADD  /open reads `token`; Website link card accepts `vgs1.`
directory/                           KEEP parked, marked in its README
```

## Slices (each shown to the owner on its own)

1. **Sign in and open the console** (headline): Supabase project + SQL, sign-up/sign-in with bot check and the Console section, developer-app Accounts (assign), box token check, `/open`, link code. *Needs the owner's Supabase steps below.*
2. **Status and alerts**: box reports, owner's site list in the developer app, the timer and the email.
3. **Offline sign-in**: sync of assigned accounts and bcrypt check on the box.
4. **Hardening**: Arabic wording review, password change on the website, keep-alive notes.

## Not verified yet (find out first, in slice 1)

- Supabase **signing keys of a public-key type** and the JWKS address on the free plan.
- A `SECURITY DEFINER` function reading the **password hash** from Supabase's own user table, and the hash format the engine must read (bcrypt expected).
- **Turnstile** as Supabase Auth's bot check, and **email confirmation switched off**.
- **pg_cron + pg_net + Edge Function + Gmail SMTP** on the free plan.
- That a token's `app_metadata` claims arrive in the access token exactly as listed.

## Owner steps (no card; I never need your passwords)

1. Create a Supabase project (choose a European region such as Frankfurt); free plan.
2. In Authentication: turn **email confirmation off**; turn **bot protection (Turnstile)** on with a free Cloudflare Turnstile key; create a **public-key JWT signing key** (ES256).
3. Send me the project address and the **public** (publishable) key only. Keep the secret/service key in a file on your PC (the developer app reads it); never paste it in chat.
4. Paste the SQL I prepare into the SQL editor, and set the Gmail app password as a Supabase secret for the email function.
