# Data model

## On the box (SQLite, engine database)

**cloud_usage** — one row per (pacific_day, model): `requests`, `tokens`. Survives restarts (P37-FR-007).

**cloud_outbox** — `id`, `kind` (`note` | `alert_frames`), `created_at`, `payload_path` or `payload_json`, `attempts`, `last_error`. Sent oldest first. Sweep items older than one sweep are deleted, never sent (P37-FR-009).

**cloud_note** (local copy shown on the console) — `id`, `camera_id`, `at`, `source` (`sweep` | `alert`), `alert_id` (nullable), `text` (nullable), `reason` (why empty), `model`, `uploaded_at`.
No person, track or face field. Ever.

## In the cloud (Supabase Postgres)

**note** — `id` (from the box, unique), `site`, `camera`, `at`, `source`, `alert_id`, `text`, `model`, `embedding vector(768)`. HNSW cosine index.
**alert frames** — Storage bucket `alert-frames/<site>/<alert_id>/<n>.jpg`, deleted after 7 days.

## States of the trial (health stage)

`off` → `waiting_for_limits` (gate G1) → `on` ⇄ `paused_quota` (until reset) / `cloud_unreachable` (since).
