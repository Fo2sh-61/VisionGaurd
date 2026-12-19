# Implementation Plan: Free cloud trial

**Branch**: `037-free-cloud-trial` (not created yet) | **Date**: 8 Dec 2026 | **Spec**: [spec.md](spec.md)

## Summary

The Jetson packs 9 cameras into one 3×3 picture every 10 minutes, and sends it straight to Gemini 3.5 Flash-Lite (free tier) for one line per room. Alerts the box already raised also send 3 frames. No blur (owner, 8 Dec 2026). A quota guard on the box counts every call per Pacific day; an outbox on the box holds notes and alert frames when the internet is down. A second free Supabase project stores notes with vectors (pgvector) and alert frames for 7 days. Two small cloud functions do the daily summary and questions (Gemini 4 Hydrogen) and the 7-day clean-up.

## Technical Context

**Language**: Python 3 (engine), TypeScript/Deno (two Supabase functions), SQL (one migration).
**Dependencies**: `google-genai` (already pinned, `interactions.create` already used by Ask), `urllib` (as `remote/report.py`). Nothing new on the box.
**Storage**: box SQLite (`cloud_outbox`, `cloud_usage`, `cloud_note`); cloud Postgres + pgvector, Storage bucket `alert-frames`.
**Testing**: pytest with a fake Gemini and a fake Supabase (no network).
**Target**: Jetson Orin Nano (production board) + Supabase free.
**Budget**: 288 sweeps + ≤160 alerts + ≤448 embeddings a day; images at `media_resolution` medium (560 tokens) for sweeps, high (1120) per alert frame.
**Constraints**: $0, no card; free limits unknown until read on our own project (gate G1).

## Constitution check

| Rule | How it holds |
|---|---|
| 1–2 face vs other | Notes carry camera, time, text, model. No person id, no track id, no face match. The prompt forbids names, ages and identities; a word filter drops a note that names an enrolled person. |
| 3 own overlay | No overlay. Descriptions show as text with their own grey "AI" badge. |
| 4 nothing untrue | No description is made up; empty notes carry a reason. Label "AI description, may be wrong", model and time. |
| 7–8 degradation | One health stage "Cloud description" with state + reason; never a 5xx. |
| 9 independence | Off by default; needs no other feature; alert hook is where events are made. |
| IV privacy | Owner-approved exception: no blur. Only alert frames kept, 7 days; nursery consent before switch-on (quickstart step 0); settings page says pictures leave unblurred. |

**Gate G1**: before switch-on, the owner reads the real limits in AI Studio and enters them; the guard refuses to start sweeps without them.

## Source code

```text
engine/vg/cloud/            # new subsystem, like remote/report.py
  mosaic.py      # 9 frames -> one 3x3 JPEG, labelled tiles
  guard.py       # per-model counts per Pacific day (copy ask/usage.py), reserve, resets_at
  outbox.py      # SQLite queue, in-order send, drop stale sweeps
  describe.py    # Gemini calls (copy ask/parser.py CloudParser style)
  uploader.py    # daemon thread: sweep timer, alert queue, outbox flush (copy Reporter)
engine/vg/features/cloud_describe.py   # per-camera worker: latest frame into a tray, rate 1/600 Hz
engine/vg/events/cloud_notes.py        # local note store (copy events/sightings.py)
engine/vg/api/live.py                  # _cloud_stage(), notes for a camera
engine/vg/config.py                    # cloud: section (off, hours, mode, limits)
cloud/supabase/migrations/001_notes.sql   # note table, vector(768), HNSW, match_notes(), cron job
cloud/supabase/functions/ask/index.ts     # summary + question -> Hydrogen
cloud/supabase/functions/sweep-old/index.ts  # delete alert frames > 7 days via Storage API
web/src/...                               # status line + AI badge only
```

The mosaic spans 9 cameras, so it lives in the subsystem; each camera's worker only takes and holds its own frame (four-file rule kept for the per-camera part).

## Phases

1. **Box, offline**: mosaic, guard, outbox, notes, health stage. Tests with fakes. No network.
2. **Gate G1**: owner reads real limits; trial switched on with the corridor camera only.
3. **Cloud**: migration, two functions, upload notes and alert frames.
4. **UI**: status line, AI badge, summary and question box.
5. **Nursery**: consent signed, 30 cameras, 5-day run against SC-001…006.
