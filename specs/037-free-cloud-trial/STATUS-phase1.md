# Spec 037 — phase 1 status (box side, no network)

**8 Dec 2026.** Branch `037-free-cloud-trial`.

> **Changed in phase 2:** the "Cloud description" line is no longer on the site's System Health. The owner decided the site must not know about the outside AI service; it is shown in the developer console only. See `STATUS-phase2.md`.

## What works (tested with a fake Gemini and a fake clock)

- **Mosaic** (`engine/vg/cloud/mosaic.py`): up to 9 cameras in one 3×3 picture, each tile numbered and named. 30 cameras make 4 pictures (9, 9, 9, 3). A camera with no fresh frame (older than 2 minutes) is a grey OFFLINE tile, and nothing the AI says about it is kept. No blur.
- **Quota guard** (`engine/vg/cloud/guard.py`): counts calls per model on Google's own day (resets 00:00 Pacific = 10:00 Cairo in winter), kept in SQLite so a restart does not reset it. Checks per-day, per-minute and tokens-per-minute limits, all read from config (none are written in the code). Keeps a reserve for alert frames on each model that may describe alerts. If Google says "quota used" first, Google wins. **Refuses every sweep until the real limits are entered** (`waiting_for_limits`). If the real limits are too small for one sweep every 10 minutes, it stretches the interval and says so (for example 20 a day → every 3 hours).
- **Outbox** (`engine/vg/cloud/outbox.py`): SQLite queue, oldest first. Alert frames are kept until they are described, however long the internet is down. A sweep older than one sweep interval is thrown away, never sent late.
- **Describer** (`engine/vg/cloud/describe.py`): the Gemini call (`client.interactions.create`, same as Ask), JSON answer only, `store=False`, 10 s timeout. Sweeps at medium resolution, alert frames at high. The prompt forbids names, ages and identities. A note that still contains an enrolled person's name (full name or any part of 3+ letters) is dropped with `named_person`; one that mentions an age, or is not a description, is dropped as `bad_answer`. Models are tried in order: Gemini 3.5 Flash-Lite, then the second pool Gemini 3.1 Flash-Lite (sweeps and alerts), then Gemma 4 (sweeps only, never alerts).
- **Notes** (`engine/vg/events/cloud_notes.py`): camera, time, sweep or alert, model, and either the text or the reason there is none. No person, track or face column — a test fails if one appears.
- **The thread** (`engine/vg/cloud/uploader.py`): sweep every 10 min inside nursery hours (07:00–19:00 by default), nothing at all outside them, alert frames queued instantly without holding the alert up, never raises.
- **Frame tray** (`engine/vg/features/cloud_describe.py`): keeps each camera's latest frame (one a minute) for the next sweep.
- **Config** (`cloud:` in `engine.yaml`, `CloudConfig` in `config.py`): off by default. The code has no limits of its own; `engine.yaml` now holds the real ones read in AI Studio on 8 Dec 2026 (research.md): 3.5 Flash-Lite and 3.1 Flash-Lite 500/day, 15/min, 250K tokens/min each; Gemma 4 26B 14,400/day, 30/min, 16K tokens/min. With these, 30 cameras every 10 minutes fit (288 sweeps on 460 after the alert reserve).
- **System Health** (`_cloud_stage()` in `api/live.py`): one "Cloud description" line — switched off; waiting for limits (or for the key); on, with "N of M used today"; "Cloud description paused: free quota used. Back at 10:00"; "Cloud unreachable since HH:MM". It always adds "Edge alerts are not affected". The same facts go out as `cloud` on the stage (`state`, `reason`, `resetsAt`, `usedToday`, `limitToday`, `everyMin`, `reduced`, `waitingAlerts`).

102 new tests in `engine/tests/test_cloud_*.py`.

## Not tried yet

- **No real Gemini call.** Only a fake client. The image format (`type: image`, base64, `resolution`) matches `google-genai` 3.8.0's types, but nobody has sent a real picture.
- **No Jetson run**, no run on the recorded clip, no webcam.
- **Not started by the engine.** Nothing in `api/app.py` builds the trial yet, so switching `enabled: true` today only makes System Health say "switched on but not running". Starting it belongs to gate G1 (phase 2), together with a Settings page for the real limits (the database should hold them, not only `engine.yaml`).
- **Alerts are not hooked yet.** `CloudTrial.alert(...)` exists and is tested; the intrusion/station/weapon alert producers do not call it yet (phase 3).
- **Model ids** `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite` and `gemma-4-26b-it` are not checked against the live model list.
- Hydrogen (summary, 20/day) and the embedding models (1,000/day; one vector per sweep picture or alert, never per room, never two models mixed) are phase 3. The guard can count them once they are listed under `limits`, but nothing calls them yet.
- No cloud store, no upload, no daily summary or questions (phase 3), no console or phone changes (phase 4). `web/` was not touched, so `wire.ts` does not have the new `cloud` field yet.
- The outbox has no size cap: a very long outage keeps every alert frame on the box (about 100 MB a day at most).

## Test results

- New cloud tests: all pass.
- `python -m pyflakes engine/vg engine/tools engine/tests`: clean.
- Full suite: **This container is not the owner's PC**: `ultralytics` and `loiterwatch` are not installed here and OpenCV has no H.264 encoder, so **22 tests failed before my change** and fail the same after it:
  - `test_appearance.py` (12) and `test_track_page.py` (1): no `loiterwatch`;
  - `test_tracker_config.py` (8): no `ultralytics`;
  - `test_recording.py::TestTheFilePlaysInABrowser::test_a_machine_without_h264_falls_back_to_mp4v` (1): encoder list differs here.
- Before: 3,501 passed, 15 skipped, 22 failed (3,538 collected).
- After: 3,603 passed, 15 skipped, 22 failed (3,640 collected) — the same 22 tests, all 102 new tests pass.
