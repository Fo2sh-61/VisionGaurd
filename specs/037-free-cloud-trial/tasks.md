# Tasks: Free cloud trial — scene descriptions for one nursery

**Input**: `specs/037-free-cloud-trial/` — plan.md, spec.md, data-model.md, contracts/cloud.md, context.md
**Tests**: required (AGENTS.md: every change ships with its tests). Fake Gemini client, fake clock, no network.
**Scope now**: plan phase 1 only — **box side, no network** (Setup, Foundational, US1–US4 box parts, Polish).
Plan phases 2–5 (gate G1, Supabase, UI, nursery run) are listed at the end and are **not** started.

Stories, from the spec's primary story and acceptance scenarios:

- **US1** Routine sweep: every switched-on camera described every 10 min in nursery hours (scenario 1, P37-FR-004/006).
- **US2** Alert frames: 3 frames behind an alert the box raised, never delaying it (scenario 2, P37-FR-005/008).
- **US3** Quota: guard per Pacific day, alert reserve, paused with reset time (scenario 3, P37-FR-002/007/013).
- **US4** Outage: outbox keeps alert frames in order, drops stale sweeps (scenario 4, P37-FR-009).
- **US5** Summary and questions in the cloud (scenario 5) — plan phase 3, not now.

## Phase 1: Setup

- [x] T001 Create the package `engine/vg/cloud/__init__.py` with the module list and the "no blur, no identity" rule in its docstring
- [x] T002 Add `CloudConfig` (off by default, nursery hours 07:00–19:00, sweep every 10 min, model, overflow model, limits per model, alert reserve, cameras) and the `cloud:` field on `EngineConfig` in `engine/vg/config.py`; unknown keys and unknown cameras refused

## Phase 2: Foundational

- [x] T003 [P] Quota guard: per-model request counts per Pacific day in SQLite (`cloud_usage`, copy `ask/usage.py::AskUsageLedger`, memory fallback), per-minute window, alert reserve, `resets_at`, states `waiting_for_limits`/`on`/`paused_quota` in `engine/vg/cloud/guard.py`
- [x] T004 [P] Outbox: SQLite queue (`cloud_outbox` + frame blobs), oldest first, attempts/last_error, stale sweeps dropped, alert frames kept until sent in `engine/vg/cloud/outbox.py`
- [x] T005 [P] Local note store `cloud_note` (camera, time, source, alert id, text or reason, model, uploaded_at — no person/track/face field) in `engine/vg/events/cloud_notes.py`
- [x] T006 [P] Tests for T002–T005 in `engine/tests/test_cloud_config.py`, `engine/tests/test_cloud_guard.py`, `engine/tests/test_cloud_outbox.py`, `engine/tests/test_cloud_notes.py`

## Phase 3: US1 — Routine sweep (MVP)

**Independent test**: 30 cameras → 4 mosaics (9,9,9,3); a fake Gemini answer becomes one note per camera; offline tile gets reason `camera_offline`, never text; nothing is sent outside hours.

- [x] T007 [P] [US1] Mosaic: up to 9 frames → one 3×3 JPEG with numbered, labelled tiles; offline tile marked; `plan_sweep(cameras)` chunks by 9 in `engine/vg/cloud/mosaic.py`
- [x] T008 [US1] Describer: Gemini via `google-genai` `client.interactions.create` (copy `ask/parser.py::CloudParser`), JSON schema, prompt forbids names/ages/identity, `named_person` filter, sweep at `medium`, 10 s timeout, injectable client in `engine/vg/cloud/describe.py`
- [x] T009 [P] [US1] Frame tray worker (latest frame per camera, no network) in `engine/vg/features/cloud_describe.py`
- [x] T010 [US1] Uploader: daemon thread like `remote/report.py::Reporter`, sweep timer inside nursery hours, never raises, in `engine/vg/cloud/uploader.py`
- [x] T011 [P] [US1] Tests in `engine/tests/test_cloud_mosaic.py`, `engine/tests/test_cloud_describe.py`, `engine/tests/test_cloud_uploader.py`

## Phase 4: US2 — Alert frames

**Independent test**: `alert(...)` returns at once, frames wait in the outbox, are described at `high` on the main model only.

- [x] T012 [US2] `CloudTrial.alert(alert_id, camera_id, frames, at)` — ≤3 frames, enqueue only, never raises, in `engine/vg/cloud/uploader.py`
- [x] T013 [US2] Alert path in the describer: `high` resolution, main model only (overflow refused) in `engine/vg/cloud/describe.py`
- [x] T014 [US2] Tests in `engine/tests/test_cloud_uploader.py` and `engine/tests/test_cloud_describe.py`

## Phase 5: US3 — Quota and health

**Independent test**: limit 5, reserve 1 → 4 sweeps then `paused_quota` with reset at 10:00 Cairo (winter); overflow model takes sweeps, never alerts; no limits → `waiting_for_limits`, nothing sent.

- [x] T015 [US3] Sweep model choice (main, then overflow, else paused) and 429 → model spent for the day in `engine/vg/cloud/uploader.py`
- [x] T016 [US3] `_cloud_stage()` in `LiveStore.health` (off, waiting_for_limits, on, paused_quota with reset time, cloud_unreachable since) and optional `cloud` status on `PipelineStage` in `engine/vg/api/live.py`, `engine/vg/api/schemas.py`
- [x] T017 [US3] Tests in `engine/tests/test_cloud_guard.py` and `engine/tests/test_cloud_stage.py`

## Phase 6: US4 — Outage

**Independent test**: describer raises "offline" → state `cloud_unreachable` since T; alert items stay; on return they go oldest first; sweeps older than one sweep are dropped.

- [x] T018 [US4] Unreachable tracking and in-order flush in `engine/vg/cloud/uploader.py`
- [x] T019 [US4] Tests in `engine/tests/test_cloud_uploader.py`

## Phase 7: Polish

- [x] T020 Run `python -m pytest engine`, `python -m pyflakes engine/vg engine/tools engine/tests`; check `git diff --stat` for CRLF damage in `api/*.py`
- [x] T021 Write `specs/037-free-cloud-trial/STATUS-phase1.md` (what works, what is not tried, pre-existing failures)

## Later (not started — plan phases 2–5)

- [x] T022 Gate G1 (owner, 8 Dec 2026: developer only, never on the site's pages): `CloudRuntime` started from `api/app.py`, `GET/POST /developer/cloud` in `engine/vg/api/developer.py`, developer console section `web/src/devconsole/sections/CloudTrial.tsx`; the cloud stage removed from the site's System Health
- [ ] T022b First real run on the Jetson with the corridor camera (owner; steps in `STATUS-phase2.md`)
- [ ] T023 Hook alert producers (`alerts/events.py` intrusion/station/weapon opened) to `CloudTrial.alert` with the 3 frames
- [ ] T024 [US5] Supabase migration (`cloud/supabase/migrations/001_notes.sql`), note + frame upload, `ask` and `sweep-old` functions, embeddings counted by the guard
- [ ] T025 Console/phone: status line, AI badge, `GET /cloud/notes?camera=`, summary and question box

## Dependencies

Setup → Foundational → US1 → (US2, US3, US4 in any order; all touch `uploader.py`, so not parallel) → Polish.
Parallel: T003/T004/T005 (different files); T007/T009 alongside T008.

## Implementation strategy

MVP = US1 with the guard and outbox underneath. Everything ships off by default, and the guard refuses sweeps until real limits are entered, so merging phase 1 sends nothing anywhere.
