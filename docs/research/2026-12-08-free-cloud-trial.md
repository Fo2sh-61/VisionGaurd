# Free cloud trial — research (8 Dec 2026)

One nursery, 30 cameras, $0. The Jetson detects, tracks and recognises; the
cloud only describes activity and scene, never identity. All pages below were
read on **8 Dec 2026**. **V** = read on the provider's own page that day.
**E** = estimate or third-party source; check before relying on it.

## 1. What the engine already has

| Need | Already in the code | Reuse how |
|---|---|---|
| Face blur | `vg/infer/faces.py` — YuNet `FaceDetector` (227 KB, OpenCV, no new model) | Blur every face it finds, on the full-size frame, before packing. Also blur the head area of every person box (`infer/persons.py`), because YuNet misses small and turned faces |
| Latest frame of a camera | `ingest/registry.py` `snapshot_jpeg()`; `ingest/framebus.py` drop-oldest subscriptions | A low-rate worker takes one frame per camera per sweep |
| Per-camera worker with threads, rate and health | `features/base.py` `FeatureWorker` | A `cloud_describe` feature: per camera, very low rate, blurs and drops one frame into a shared tray. No concurrency code |
| Outbound thread that never blocks the box | `remote/report.py` `Reporter` (daemon, 10 s timeouts, states `connected / cannot_reach / rejected`) | Same shape for the uploader |
| Supabase calls from the box | `remote/supabase_link.py` (publishable key, outbound only) | Same link style for the trial project |
| Daily allowance kept across restarts | `ask/usage.py` `AskUsageLedger` (one row per day in SQLite) | Quota guard counts requests per **Pacific** day |
| Rolling budget with a reset time | `remote/budget.py` `TrafficBudget` (`over()`, `resets_at()`) | "Cloud description paused until HH:MM" |
| Gemini client + key handling | `ask/parser.py` `CloudParser`, `GEMINI_API_KEY` in `.env` | Same SDK and key rules |
| "The edge already flagged something" | `alerts/events.py` `AlertEvent` (`intrusion_opened`, `station_absent`, …) | Hook where the event is **made**, not where it is delivered, so the cloud never needs alert delivery switched on (rule 9) |
| Saving events | `events/sightings.py`, `db.py` (WAL SQLite) | `events/cloud_notes.py` + a small outbox table |
| Honest health | `api/live.py` `health()` stage list, `_*_stage()` with reasons | One new stage: "Cloud description" with its state and reason (rule 8) |

**Four-file fit:** `infer/` gets no new model (Gemini is remote, nothing downloaded).
`features/cloud_describe.py` (per-camera blur + tray), `events/cloud_notes.py`
(store descriptions + outbox), `api/live.py` (health stage + notes). The mosaic
packer, uploader and quota guard are one subsystem like `Reporter`
(`vg/cloud/`), because a mosaic spans 9 cameras and a FeatureWorker serves one.

**The rules this must keep:** descriptions name nobody and are never joined to a
face match (rules 1–2). They show as "AI description — may be wrong", in their
own neutral colour, with model and time (rules 4–5, constitution III). The cloud
never raises an alert; it only adds words to one the edge already raised. If the
blur cannot run, **nothing is uploaded**.

## 2. Gemini (re-checked)

| Fact | Status | Source |
|---|---|---|
| Egypt is on the supported list | V | ai.google.dev/gemini-api/docs/available-regions |
| 3.5 Flash-Lite, 4 Hydrogen and Gemma 4 are free of charge on the free tier | V | ai.google.dev/gemini-api/docs/pricing |
| Free tier: "Used to improve our products: **Yes**" (all three) | V | same page |
| Limits are per **project**, not per key; daily count resets at **midnight Pacific** | V | ai.google.dev/gemini-api/docs/rate-limits |
| Google no longer publishes free limits for these models; only your own project's page shows them | V | same page ("View your active rate limits in AI Studio") |
| Flash-Lite free: 15 RPM | E | activepieces.com, Dec 2026 |
| Flash-Lite free: 500 RPD, 250K TPM | E — **not found anywhere official** | your report |
| Gemma 4 26B: 30 RPM, 14.4K RPD | E — not found | your report |
| Our own project once got **20 requests/day** on a Flash model when guides said 1,500 | V (our evidence) | `specs/010-ask/evidence/routing.md`, 30 Aug 2026 |

**What this means:**
- Midnight Pacific is **10:00 in Cairo** (winter). The "day" restarts mid-morning, during the nursery day. The guard must count by Pacific day.
- 288 + 160 + 50 = 498 against a claimed 500 leaves no room for retries. **First trial step: read the real limits on our own project.** If it says 20, the plan changes.
- Whatever we upload may be read by Google's reviewers. Blur is not optional.

## 3. Hosting the small cloud service

Our volume: ~450 calls a day (~13,500 a month).

| Service | Free limit | Card? | Sleeps? | What breaks first for us | Status |
|---|---|---|---|---|---|
| **Supabase Edge Functions** | 500,000 calls/month; 150 s per call; 2 s CPU; 256 MB | No | No (project pauses after 7 days with no database use; the box already reports every minute) | Nothing at our volume | V supabase.com/docs/guides/functions/limits, supabase.com/pricing |
| Cloudflare Workers | 100,000 requests/day; **10 ms CPU** per request | No | No | 10 ms CPU may not cover handling a 300 KB picture | V limits, E on CPU |
| Render free web service | 750 h/month; 512 MB; sleeps after 15 min idle, ~1 min to wake; 5 GB bandwidth; files lost on sleep | No | Yes | Bandwidth if pictures pass through it | V render.com/docs/free |
| Railway | Free plan $5 of use/month, sleeps when idle | No | Yes | Credit runs out | E snapdeploy.dev, 3 Dec 2026 |
| Google Cloud Run | Free allowance counted per billing account | **Yes** (billing account) | Scales to zero | Card | V cloud.google.com/run/pricing |
| Fly.io | $1 for 7 days without card; $5/month **with** card | Yes for lasting use | — | Card | V docs.fly.io/about/free-plan |
| Oracle Always Free | Large free VM | **Yes** (card check) | No | Card | E |
| Koyeb | One free instance | Yes ($29 hold, our 25 Nov check) | — | Card | E |
| Deno Deploy | 1M requests/month | No | — | **Closes April 2027** | V docs.deno.com |

## 4. Postgres for event memory

Our volume: ~450 notes a day, ~1–4 KB each ⇒ about 2 MB a day, 60 MB a month.

| Service | Free limit | Card? | Sleeps? | pgvector | What breaks first | Status |
|---|---|---|---|---|---|---|
| **Supabase** | 500 MB database; 2 active projects; no backups | No | Pauses after 7 quiet days (we are never quiet) | Yes | 500 MB after ~8 months at this rate | V supabase.com/pricing |
| Neon | 1 GB per project, 100 compute-hours/project/month, 5 GB egress | No | Stops after 5 min idle, wakes on use | Yes | Compute-hours if kept busy all day | V neon.com/pricing |
| Aiven | 1 GB, 1 CPU, 20 connections, backups included | No | Powered off when unused (email first) | "extensions" — pgvector not confirmed | Power-off | V aiven.io/docs |
| Render Postgres | — | No | — | — | **Deleted after 30 days** | E |

## 5. Storage for blurred frames

Our volume: 288 mosaics + 480 alert frames a day × ~100 KB ⇒ **~77 MB a day, ~2.3 GB a month.**

| Service | Free limit | Card? | What breaks first | Status |
|---|---|---|---|---|
| **Supabase Storage** | 1 GB, 50 MB per file; 5 GB egress/month | No | Full in ~13 days unless we delete. **Keep 7 days ⇒ ~540 MB** | V supabase.com/pricing (50 MB: E) |
| Backblaze B2 | 10 GB, all API calls free | Not confirmed | — | V pricing, E on card |
| Cloudflare R2 | 10 GB | **Yes** (card to switch it on) | Card | E community.cloudflare.com + users |
| Firebase Storage | — | **Yes** (Blaze plan only since Sept 2024) | Card | V firebase.google.com FAQ |
| Google Cloud Storage | 5 GB | Yes (billing account) | Card | E |
| Keep frames on the Jetson | its own disk | — | Not reachable when the site is offline | — |

## 6. Recommendation

**One stack: a second, separate free Supabase project** (the website's account
project stays untouched; free plan allows 2 active projects).
- Postgres for the notes (plain text search now; pgvector is there for later).
- Storage for blurred frames, **deleted after 7 days** (~540 MB of 1 GB).
- Edge Functions for the daily summary and questions (Gemini 4 Hydrogen).
- No card, Egypt already works for us (spec 035 is live on Supabase), one dashboard, no sleep problem.

**Why not the others:** Cloud Run, Fly, Oracle, R2, Firebase Storage need a card.
Render sleeps and loses files. Workers' 10 ms CPU is tight for pictures.

**Fallback:** **Neon** (Postgres, 1 GB, no card) for the notes, **frames stay on
the Jetson** (text only in the cloud), and the summary runs on the Jetson.
Nothing else to host.

**Risks, in order:** (1) the real Gemini daily limit on our project may be far
below 500; (2) Google may read uploads; (3) Supabase free has no backups;
(4) Supabase Storage fills in ~13 days if the 7-day delete ever stops.
