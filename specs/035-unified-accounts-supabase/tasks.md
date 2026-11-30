# Tasks: One account for the website and every site

Order is by slice. `[P]` = can run in parallel with its neighbours (different files).

## Slice 1 — Sign in and open the console

- [ ] T001 Owner: create the Supabase project and settings (plan, "Owner steps")
- [ ] T002 `supabase/migrations/001_tables.sql`: `site`, `assignment` (one site per person), `alert_recipient`, `site_status`, `outage`, `audit`; row rules so a signed-in person reads only their own rows
- [ ] T003 `supabase/migrations/002_functions.sql`: `report`, `site_accounts`, `site_link_for_me`, `list_sites_for_owner` (guarded by the site secret / by `vg_super`)
- [ ] T004 [P] `website/account/` and the site header: sign-up (name, email, password, bot check) and sign-in as part of the normal site, never a redirect; name and initial in the header; the app download section for signed-in people; English and Arabic; words in one file; no `innerHTML` with server data
- [ ] T005 [P] `website/account/console.js`: a **Console** section/page shown only when the signed-in person's claims carry a site (or they are the owner); opening it fetches the site link and goes to `…/console/#/open?link=…&token=…`; owner sees a site list first; offline site → plain words; nothing opens by itself
- [ ] T006 [P] `engine/vg/remote/jwt_check.py` + tests: ES256 check against cached public keys, all claim rules, no network at check time
- [ ] T007 `engine/vg/remote/supabase_link.py`: `vgs1.` link code, saved under `website_link`, public-key cache (refreshed when online)
- [ ] T008 `POST /auth/website` takes a `token` (engine `api/app.py`, `schemas.py`); super sessions leave no record on the site; refusals as before
- [ ] T009 [P] `web/` + `mobile/`: `/open` reads `token`; Website link card accepts `vgs1.`; keep parity
- [ ] T010 [P] Developer app "Accounts": list sign-ups, assign/remove site and role, make a site (shows the link code once), mark yourself owner; service key read from a file on the PC; each change logged first
- [ ] T011 Verify the "not verified yet" list against the real project; write the results into `research.md`
- [ ] T012 Slice 1 check: sign up (nothing redirects, no Console section) → assign in the developer app → Console section appears → open it → inside the Jetson console (by eye)

## Slice 2 — Status and alerts

- [ ] T013 Box reporter sends to Supabase's `report` (reuse spec 033's `report.py` body and whitelist)
- [ ] T014 Developer app: site list with Online / Offline since / Never reported, last-known values "as of"
- [ ] T015 `supabase/migrations/003_outages.sql`: 5-minute rule with a 5-minute wait after a restart; one down and one back row per outage; pg_cron every minute
- [ ] T016 `supabase/functions/notify/`: email to the owner and the ticked people through Gmail SMTP
- [ ] T017 Tests: whitelist, restart grace, flapping gives one down and one back

## Slice 3 — Offline sign-in

- [ ] T018 Engine: read Supabase's hash format (`bcrypt`), never rehash, tests with real hashes
- [ ] T019 Sync every 5 minutes: upsert assigned accounts, remove unassigned, keep the local-only account untouched
- [ ] T020 Test with the Jetson's internet unplugged (by eye) and a password changed on the website

## Slice 4 — Hardening

- [ ] T021 Arabic wording review; right-to-left check by eye
- [ ] T022 Keep-alive note and a weekly export of accounts to the owner's PC (free plan has no backups)
- [ ] T023 Mark `directory/README.md` as parked; mark spec 033's directory part as superseded

## Review

- [ ] T024 Read every changed file; full engine suite; both `tsc`; parity; hand-over notes
