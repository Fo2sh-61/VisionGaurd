# Implementation context: Free cloud trial

**Written by `/speckit-plan` on 8 Dec 2026, against commit `f21a5f3`.**

> Verify before trusting. Anchors drift — search for the symbol.

## 1. Anchors

| File | Anchor | Shape today | The edit |
|---|---|---|---|
| `features/base.py` | `class FeatureWorker` | subclass implements `analyse(frame)`; rate via `set_rate`, `RESULT_TTL_SECONDS = 3.0` (too short for a 10-min tray — keep the tray in the subsystem, not as `Result`) | `features/cloud_describe.py` |
| `ingest/registry.py` | `snapshot_jpeg(` | `(quality=80, max_width=1280) -> bytes or None` | alternative frame source if the worker is overkill |
| `remote/report.py` | `class Reporter` | daemon thread, `report_once()`, states `not_set/connected/cannot_reach/rejected`, 10 s timeouts, never raises | copy shape for `cloud/uploader.py` |
| `remote/supabase_link.py` | `post_report` | publishable key in `apikey` header, never in `Authorization` | trial needs a service key for writes: `.env` only, never logged |
| `ask/usage.py` | `class AskUsageLedger` | one row per day, memory fallback, `spend(day, tokens)` | copy for `cloud/guard.py`, key by Pacific day + model |
| `remote/budget.py` | `TrafficBudget.resets_at` | hourly buckets, JSON file | idea only: the guard reports `resets_at` |
| `ask/parser.py` | `CloudParser` | `genai.Client(api_key=...)`, `client.interactions.create`, key `GEMINI_API_KEY` | copy call + error handling for `cloud/describe.py` |
| `alerts/events.py` | `intrusion_opened`, `station_absent`, `weapon_opened` | build `AlertEvent`s | hook at the producer, not `alerts/service.py` delivery (rule 9) |
| `api/live.py` | `def health(` | `pipeline=[...]` list of `self._*_stage()`; any unhealthy stage raises severity | add `self._cloud_stage()` |
| `config.py` | `WebsiteConfig.parse` | dataclass + `parse(raw, path)` pattern, `website` field on the root config | add `CloudConfig` the same way |

## 2. Copy, not invent

- Store with lock + WAL → `events/sightings.py`, `db.connect`
- Daemon outbound thread → `remote/report.py::Reporter`
- Health stage → any `_*_stage` in `api/live.py`
- Wire type → subclass `Wire`, clamp `Fraction`s

## 3. Traps

- CRLF: `api/*.py`, `services/*.ts`, `types.ts`, `STATUS.md`. Check `git diff --stat`.
- Gemini daily count resets at **midnight Pacific**, not Cairo.
- Deleting `storage.objects` rows by SQL leaves files behind; delete through the Storage API.
- The Jetson has no `google-genai` yet unless Ask cloud was installed there (Ask runs local) — check `pip show google-genai` on the board.
- Concurrent sessions edit this tree; do not touch `.specify/feature.json`.
- Known flaky tests: `test_recording` forgotten-recording, `test_lost_bag` interest-lapse.

## 4. Baseline

`python -m pytest engine` on 8 Dec 2026, this PC: **3,520 passed, 6 skipped, 0 failed** (9 min 21 s). The count must not drop.
