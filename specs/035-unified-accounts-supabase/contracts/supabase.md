# Contract: Supabase project, tokens, functions (slice 1)

Fixed values (all public by design):

| Name | Value |
|---|---|
| Project URL | `https://eepvhvxghswawfcrpznq.supabase.co` |
| Publishable key | `sb_publishable__dxDWpW4_XP2V9_g2enmfw_q1h0_GcK` (sent in the `apikey` header only; it is NOT a JWT, never in `Authorization`) |
| Turnstile site key | `0x4AAAAAAGZbqbpjgaifj9LY` (hostnames `www.vision-guard.org`, `vision-guard.org`) |
| Signing keys | 2 ES256 keys at `<url>/auth/v1/.well-known/jwks.json` |
| Secret key | **never in the repo, never in chat, never read by helpers.** On the owner's PC only: `%USERPROFILE%\.visionguard\supabase_secret.key` (one line, `sb_secret_...`). Only the developer app reads it, at run time. |

## Access token (what the website page and the Jetson see)

Supabase Auth's access token: ES256, header `kid` matches a JWKS key, claims `iss = <url>/auth/v1`, `aud = authenticated`, `exp` (1 hour), `sub` (uuid), `email`, `user_metadata.name`, and `app_metadata`:

```json
{ "vg_site": "s1", "vg_role": "admin", "vg_super": false }
```

`vg_site` / `vg_role` are absent for an unassigned person. `vg_super: true` only for the owner. `app_metadata` can be changed **only** with the secret key.

## Tables (schema `public`; row security ON; users can read only their own `assignment` row)

- `site(id text pk, name text, secret_hash text, created_at timestamptz)`; `secret_hash = encode(digest(secret,'sha256'),'hex')`
- `assignment(user_id uuid pk → auth.users, site_id → site, role text check in ('admin','it'), assigned_at)` (one site per person)
- `alert_recipient(user_id, site_id)` pk both
- `site_status(site_id pk, received_at timestamptz, body jsonb)` (database clock)
- `outage(id, site_id, since, down_sent bool, back_at, back_sent bool)` (slice 2)
- `audit(id, at, actor, action, subject, detail)`

## Functions (SQL, `SECURITY DEFINER`, `search_path = public, extensions`; `execute` granted to `anon, authenticated`)

REST: `POST <url>/rest/v1/rpc/<name>` with header `apikey`, JSON body of named parameters.

1. `report(p_site text, p_secret text, p_body jsonb) returns void`: secret must match, `p_body` must have **exactly** the keys `v, site_name, serial, version, licence, cameras, relay` (spec 033 `contracts/report.md`), else `raise exception` with a plain sentence; upserts `site_status` with `now()`.
2. `site_accounts(p_site text, p_secret text) returns table(email text, name text, role text, password_hash text)`: rows for that site's assigned people only (slice 3 uses it).
3. `my_site() returns table(site_id text, name text, role text, state text, since timestamptz, as_of timestamptz, relay_url text, fingerprint text)`: for `auth.uid()`; `state` is `online` (last report < 5 min), `offline`, or `never`. Called with the person's access token in `Authorization: Bearer`.
4. `owner_sites() returns table(...same...)` for every site; raises unless `auth.jwt()->'app_metadata'->>'vg_super' = 'true'`.

## Link code (pasted once on the box, as for spec 033)

`vgs1.` + base64url(JSON, `=` padding stripped) of `{ "v":1, "url":"<project url>", "key":"<publishable key>", "site":"s1", "secret":"<random 32+ chars>" }`.

## Box endpoints (extends `specs/033-site-accounts-box-list/contracts/box-endpoints.md`)

- `GET/PUT/DELETE /remote/website` as before; `PUT` accepts `vgs1.` codes (and still `vgl1.` codes). A `vgs1.` link reports to `POST <url>/rest/v1/rpc/report` with header `apikey: <key>` and body `{ "p_site":…, "p_secret":…, "p_body":<report body> }` (answer `200` or `204` = accepted; `4xx` with a JSON `message` = refused: show that sentence; network error/5xx = cannot reach).
- `POST /auth/website` body `{ "token": "<access token>" }` (the old `{ "ticket": … }` stays accepted for `vgl1.` links). Checks: ES256 signature against the cached JWKS public keys (fetched from `<url>/auth/v1/.well-known/jwks.json`, cached in the settings store, refreshed when online and when an unknown `kid` is met; **verification itself needs no network**), `iss`, `aud`, `exp` (and not more than 1 h 5 min ahead), `app_metadata.vg_site == this box's site` **or** `vg_super == true`; role = `vg_role` (super → `admin`). Finds the local account by `email_key(email)`; if none, creates it from the claims with an unusable password (the local-only account is never touched). Success body = the body `POST /auth/login` returns; refusal = `200 {"refused": "<plain words>"}`, same words as `ticket.md` plus "This account is not assigned to this site." A **super** session writes no sign-in record on the site and its account row is not listed in the site's Users page (owner's decision, 30 Nov 2026).

## Open address (website → app)

`https://www.vision-guard.org/console/#/open?link=<site link>&token=<access token>` (phone app: `/app/`); `<site link>` is `https://www.vision-guard.org/console/#site=<url-encoded relay url>&fp=<fingerprint>` exactly as the engine builds it. The app removes the fragment at once (already built).

## Developer app (owner's PC only; talks to Supabase with the secret key)

Local server routes (`engine/tools/dev_console.py`), JSON, never returning the secret key:
`GET /local/accounts` (every Auth user: id, email, name, created_at, last_sign_in_at, plus assignment `{site_id, role, alert}` and `vg_super`), `POST /local/accounts/assign` `{user_id, site_id, role}`, `POST /local/accounts/unassign` `{user_id}`, `POST /local/accounts/alert` `{user_id, site_id, on}`, `POST /local/accounts/super` `{user_id, on}`, `GET /local/sites`, `POST /local/sites` `{id, name}` (makes the secret, stores its hash, returns the `vgs1.` code **once**). Every change writes an `audit` row first, then changes `app_metadata` through the Auth admin API and the `assignment` row through the REST API.
