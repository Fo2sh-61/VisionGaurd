# POC Checkpoints

## How to restore a checkpoint
1. `git checkout 002-low-latency-counting`
2. Copy the exact file contents listed under that checkpoint into `poc/`
3. `cd poc && python app.py`

---

## Checkpoint 1 — 2026-03-12
**Branch**: `002-low-latency-counting`
**Status**: FULLY WORKING — live feed + IN/OUT counting + auto-reconnect

### Working Features
- Live RTSP stream from DVR (H.265, TCP transport, low-latency FFmpeg flags)
- YOLOv8n person detection (CUDA fallback; auto-upgrades to TRT engine on first run)
- ByteTrack persistent tracking with track IDs displayed per detection
- LineZone horizontal line counter — cumulative IN / OUT counts
- Auto-reconnect on stream drop (3-second backoff, prints status)
- R keypress resets counts + clears tracker state
- Q keypress quits cleanly

### Files and State
| File | Description |
|------|-------------|
| `poc/app.py` | Entry point — display loop, Q/R keypress, main thread only |
| `poc/config.py` | Constants: RTSP URL, FFmpeg opts, model paths, inference settings |
| `poc/inference.py` | InferenceEngine — YOLO → ByteTrack → LineZone → annotated frame |
| `poc/reader.py` | FrameReader — grab loop thread, resize, auto-reconnect |
| `poc/requirements.txt` | ultralytics>=8.2, supervision>=0.21, opencv-python>=4.8, numpy |
| `poc/yolov8n.pt` | YOLOv8n weights (6.5 MB) |

### Key Config Values (config.py)
```python
RTSP_URL         = "rtsp://REDACTED:REDACTED@<private-ip>:554/Streaming/Channels/1402"
FFMPEG_OPTIONS   = "rtsp_transport;tcp|fflags;nobuffer|flags;low_delay|..."
PT_MODEL         = "yolov8n.pt"
ENGINE_MODEL     = "yolov8n.engine"
CONFIDENCE       = 0.40
INFER_IMGSZ      = 320
INFERENCE_DEVICE = 0
FRAME_W, FRAME_H = 320, 240
LINE_Y_NORM      = 0.45
TRACK_BUFFER     = 45
```

### Known Bugs Fixed
- `sv.ByteTrack(track_buffer=...)` → renamed to `lost_track_buffer` in supervision >=0.21

### How to Run
```bash
cd poc
python app.py
```

### Library Versions (confirmed working)
- ultralytics >= 8.2
- supervision >= 0.21
- opencv-python >= 4.8
- numpy (any recent)
- torch (CUDA 12.7, installed separately from pytorch.org)
- tensorrt (optional — auto-detected; falls back to CUDA if unavailable)

---

## Checkpoint 2 — 2026-03-15
**Branch**: `003-enhance-detection`
**Status**: FULLY WORKING — live feed + IN/OUT counting + instantaneous FPS overlay + CUDA inference

### Working Features
- Live RTSP stream from any camera via auto-detected path (probed via cv2)
- YOLOv8s person detection on CUDA (torch 2.10.0+cu128, RTX 2080 Ti confirmed)
- ByteTrack persistent tracking with track IDs per detection
- LineZone horizontal line counter — cumulative IN / OUT counts
- Instantaneous FPS shown in top HUD (EMA-smoothed, updates every frame)
- Auto-reconnect on stream drop (3s backoff)
- R keypress resets counts + tracker state; Q quits cleanly
- Config supports multiple camera sources with commented-out alternates

### Files and State
| File | Description |
|------|-------------|
| `poc/app.py` | Entry point — display loop, Q/R keypress, main thread only |
| `poc/config.py` | Constants: RTSP URLs (2 cameras commented), FFmpeg opts, model paths |
| `poc/inference.py` | InferenceEngine — YOLO → ByteTrack → LineZone → annotated frame + FPS HUD |
| `poc/reader.py` | FrameReader — grab loop thread, resize, auto-reconnect |
| `poc/requirements.txt` | ultralytics>=8.2, supervision>=0.21, opencv-python>=4.8, numpy |
| `poc/yolov8s.pt` | YOLOv8s weights (upgraded from yolov8n for better accuracy) |

### Key Config Values (config.py at checkpoint)
```python
# Active camera (swap comment to switch):
RTSP_URL         = "rtsp://REDACTED:REDACTED@<private-ip>:554/stream1"
# RTSP_URL       = "rtsp://REDACTED:REDACTED@11.6.23.13:554/Streaming/Channels/101"
# RTSP_URL       = "rtsp://REDACTED:REDACTED@<private-ip>:554/Streaming/Channels/702"  # DVR

PT_MODEL         = "yolov8s.pt"
ENGINE_MODEL     = "yolov8s.engine"
CONFIDENCE       = 0.40
INFER_IMGSZ      = 320
INFERENCE_DEVICE = 0
FRAME_W, FRAME_H = 320, 240
LINE_Y_NORM      = 0.45
TRACK_BUFFER     = 45
```

### Environment
- Python 3.14 system install (torch 2.10.0+cu128 works; TRT bindings not yet available for 3.14)
- Python 3.12 venv at `poc/.venv` — partially set up for future TRT install (needs C: disk space)
- TRT install deferred — CUDA inference is sufficient for single-camera POC

### Known Bugs Fixed
- `sv.ByteTrack(track_buffer=...)` → `lost_track_buffer` in supervision >=0.21
- RTSP 401: wrong credentials; 404: wrong stream path — auto-probed fix applied

### How to Run
```bash
cd poc
python app.py
```

---

## Checkpoint 3 — 2026-04-05
**Branch**: `003-enhance-detection`
**Status**: FULLY WORKING — attendance system with face recognition, dedup, session summary
**Folder**: `poc1/` (renamed from `poc/`)

### Working Features
- Everything from Checkpoint 2 (YOLO detection, ByteTrack, counting, FPS overlay)
- Face enrollment: multi-template (all individual embeddings stored, not averaged)
- Face recognition: YuNet detection + ArcFace embedding via ONNX (GPU)
- Sharpness selector: rolling buffer of 10 frames per track, picks sharpest for recognition
- Attendance logger: SQLite DB, 5-minute dedup per person per session
- Display overlay: name + confidence on bbox (yellow), green flash "RECORDED" on first log
- Session summary: printed on Q-quit — shows seen/logged/dedup counts + DB records today
- Vertical counting line: adapted for side-mounted camera (left-to-right crossing)
- Unknown rejection: non-enrolled persons correctly rejected (never logged)

### Files
| File | Description |
|------|-------------|
| `poc1/app.py` | Entry point — display loop, Q/R keypress, prints session summary |
| `poc1/config.py` | Constants: RTSP URLs, model paths, vertical line config |
| `poc1/inference.py` | InferenceEngine — YOLO + ByteTrack + LineZone + async recognition |
| `poc1/reader.py` | FrameReader — grab loop thread, resize, auto-reconnect |
| `poc1/face_utils.py` | FaceAnalyzer — YuNet detection + ArcFace embedding (ONNX GPU) |
| `poc1/recognizer.py` | Recognizer — multi-template cosine match, threshold 0.55 |
| `poc1/attendance.py` | AttendanceLogger — SQLite writer with 5-min dedup |
| `poc1/enroll.py` | CLI enrollment: `python enroll.py --folder known_faces/` |
| `poc1/frame_buffer.py` | Per-track rolling frame buffer with sharpness scoring |
| `poc1/known_faces.pkl` | Enrolled embeddings (Fo2sh, 7 photos) |
| `poc1/models/` | YuNet + ArcFace ONNX model files |
| `poc1/yolov8s.pt` | YOLOv8s weights |

### Key Stats
- Real person confidence: 0.877 | Impostor score: 0.435 | Threshold: 0.55
- Recognition latency: ~17ms async | FPS: 68–82

### How to Run
```bash
cd "E:\British School"
.venv\Scripts\python.exe poc1\app.py
```

---

## Checkpoint 4 — 2026-04-21 — M1 Foundation
**Branch**: `004-multicam-person-tracking`
**Status**: M1 COMPLETE — re-ID engine + camera abstraction + enrollment DB + role/audit modules in place; fixture-free tests pass; binary fixtures pending for full re-ID validation.
**Milestone**: Phase 2 (Foundational) of `specs/004-multicam-person-tracking/tasks.md`

### Modules Complete (src/tracking/)
| Module | Purpose |
|--------|---------|
| `camera_source.py` | `CameraSource` dataclass; `open()` + `validate()` for webcam / IP / DVR |
| `body_matcher.py` | OSNet AIN 512-d L2-normalized embeddings (promoted from poc2) |
| `face_matcher.py` | YuNet + ArcFace 512-d L2-normalized embeddings (promoted from poc1) |
| `enroll_db.py` | `EnrolledPerson` dataclass + `enroll_person()` / `get_profile()` / `load_profiles()` → `data/enrolled/profiles.pkl` |
| `detector.py` | `PersonDetector` — YOLOv8s @ 320px, class=person only |
| `reid_engine.py` | `ReIDEngine.score_person(crop, profile) -> (score, label)`; face_override + body fusion + margin rule |
| `roles.py` | `check_operator` / `check_admin` / `require_*`; loads `config/users.yaml` (fail-closed) |
| `audit_logger.py` | Append-only JSONL writer to `data/audit/audit.jsonl` |

### Config & Structure
- `config/tracking_config.yaml` — thresholds (cross_camera_match=0.48, high=0.80, medium=0.60), fusion, realtime, historical, query, report
- `config/cameras.yaml.template`, `config/users.yaml.template` — live copies git-ignored
- `data/{enrolled,sightings,audit,reports}/.gitkeep` — dirs created, all contents git-ignored
- `tests/fixtures/README.md` — lists 8 required binary assets

### Test Run (fixture-free subset)
```
pytest tests/test_config.py tests/test_camera_source.py tests/test_body_matcher.py \
       tests/test_face_matcher.py tests/test_enroll_db.py tests/test_detector.py \
       tests/test_reid_engine.py -v
→ 6 passed, 7 skipped (fixture files absent)
```
Skipped tests auto-run when fixtures are supplied in `tests/fixtures/`.

### Enrolled Profiles
None yet — enrollment deferred until fixtures available or until M2 demo setup.

### How to Resume
```bash
cd "E:\British School"
.venv\Scripts\python.exe -c "import sys; sys.path.insert(0,'src'); from tracking.reid_engine import ReIDEngine; ReIDEngine()"
# → should import without error
.venv\Scripts\python.exe -m pytest tests/ -v
```
Next: Phase 3 (Real-Time Mode / M2) — `display.py`, `alert.py`, `realtime_session.py`, `test_realtime_latency.py`.

---

## Checkpoint 5 — 2026-04-22
**Branch**: `004-multicam-person-tracking`
**Milestone**: M2 — Real-Time Tracking Session (Phase 3 complete)
**Status**: STRUCTURAL — all runnable tests pass, live-demo hardware verification pending fixtures + real cameras

### Working Components
- Single-session `RealtimeSession` with module-level `threading.Lock` for exclusivity
- Thread-per-camera `CameraReader` with lock-protected latest-frame buffer + monotonic capture timestamp + auto-reconnect (3s backoff)
- Main loop: read latest frames → `PersonDetector.detect_persons` → `ReIDEngine.score_person` → build `Sighting` → append live log → `AlertManager.beep()` on HIGH/MEDIUM
- Capture-to-sighting latency collected in `latencies_ms[]`; median reported in `SessionResult.latency_ms_median`
- Composite display via `TrackingDisplay.build_frame` — camera-name overlay drawn ON each frame (preserves shape[0]), recent-sightings sidebar hstacked on right
- `AlertManager.beep()` runs in daemon thread (winsound on Windows, terminal bell `\a` on posix) — returns in < 50ms
- Audit log entry written at session end (confirmed/uncertain counts, access_denied flag, status COMPLETE/FAILED)
- `SessionBusyError` raised on concurrent `run()` attempt

### Files and State
| File | Description |
|------|-------------|
| `src/tracking/sighting.py` | Shared `Sighting` dataclass (used by realtime + historical) |
| `src/tracking/display.py` | `TrackingDisplay.build_frame/update/close`; label colors HIGH=green / MEDIUM=yellow / LOW=orange / UNCERTAIN=grey |
| `src/tracking/alert.py` | `AlertManager.beep()` — non-blocking daemon thread; freq/duration from `tracking_config.yaml` |
| `src/tracking/realtime_session.py` | `CameraReader`, `_SESSION_LOCK`, `SessionBusyError`, `SessionResult`, `RealtimeSession.run/stop` |
| `tests/test_display.py` | Composite width > single-frame, height preserved (480) |
| `tests/test_alert.py` | `beep()` returns in < 50ms |
| `tests/test_realtime_session.py` | Start-stop within 3s; `SessionBusyError` on concurrent start |
| `tests/test_realtime_latency.py` | Fixture-gated: plays `test_clip_30s.mp4` via virtual CameraSource, asserts median ≤ 2000ms |

### Test Run
```
pytest tests/ -v
→ 11 passed, 8 skipped, 1 warning in 43.84s
```
Skipped: fixture-gated tests (`test_clip_30s.mp4`, `person_crop.jpg`, `face_reference.jpg`, etc. absent).
T024 (display), T025 (alert), T026 (realtime_session) all executed and passed.
T027 (latency) skipped — needs `tests/fixtures/test_clip_30s.mp4`.

### Deferred / Stub
- `report_hook` parameter on `RealtimeSession.run` is a callable slot — wired in Phase 5 (T035)
- PDF generation at session end is a no-op until `report_generator.py` exists

### How to Resume
```bash
cd "E:\British School"
.venv\Scripts\python.exe -m pytest tests/test_realtime_session.py tests/test_display.py tests/test_alert.py -v
# → 5 passed
```
Next: Phase 4 (US1 Historical Search) — `footage_reader.py`, `sighting_builder.py`, `historical_query.py` + tests (T028-T033).

---

## Checkpoint 6 — 2026-04-23 — M3 Implementation Complete (pre-acceptance)
**Branch**: `004-multicam-person-tracking`
**Milestone**: M3 pre-polish — Phases 4, 5, and 6 all complete (tasks T028–T040)
**Status**: IMPLEMENTATION COMPLETE. Hardware-gated acceptance runs (T041 threshold sweep + T042 3× consecutive demo) not yet executed — templates prepared in `evidence/`.

### What's Done
- **Phase 4 (Historical Search)**: `footage_reader.py`, `sighting_builder.py`, `historical_query.py` — RTSP time-seek + local clip, 5s-gap merge, UNCERTAIN split, thumbnail write, single-query lock, progress to stderr, audit on every terminal state.
- **Phase 5 (Report)**: `report_generator.py` — 5-section A4 PDF (identity header, movement timeline, route summary, grey uncertain section, metadata footer); wired into `realtime_session.run()` and `historical_query.run()` as default hook; per-sighting thumbnails saved to `data/sightings/<id>/`.
- **Phase 6 (CLI + Audit)**: `src/cli/tracking_query.py` — `realtime`, `query`, `enroll`, `list-persons`, `list-cameras`, `validate-camera`; contract exit codes 0/1/2/3/4/5/10; progress stderr / JSON stdout; `--clip camera_id=path` override for historical mode on exported clips.
- **Evidence package** (phase 7 partial):
  - `evidence/demo_script.md` — step-by-step reproducible operator instructions
  - `evidence/assumptions.md` — honest stakeholder-disclosure of POC limits
  - `evidence/threshold_tuning.md` — T041 runbook template (awaiting execution)
  - `evidence/test_results.md` — T042 3-run results template (awaiting execution)

### What's Remaining
- **T041** — controlled threshold-tuning sweep on live hardware (0.40–0.65 step 0.05). Fill `evidence/threshold_tuning.md` results table; commit selected threshold to `config/tracking_config.yaml`.
- **T042** — 3× consecutive demo runs (Real-Time + Historical). Fill `evidence/test_results.md` results table.
- **Phase A regression check** — quick poc1 attendance smoke test before stakeholder demo.

### Test Run
```
.venv\Scripts\python.exe -m pytest tests/ -v --ignore=tests/test_realtime_latency.py
→ 43 passed, 8 skipped, 1 warning
```
Skipped are fixture-gated on binary assets listed in `tests/fixtures/README.md`.

### Files Added/Modified Since Checkpoint 5
| Path | Change |
|------|--------|
| `src/tracking/footage_reader.py` | New — RTSP time-seek + local clip iterators |
| `src/tracking/sighting_builder.py` | New — merge/sort/split + thumbnail writer |
| `src/tracking/historical_query.py` | New — Historical Mode orchestrator, single-query lock, audit, default report hook |
| `src/tracking/report_generator.py` | New — 5-section reportlab PDF |
| `src/tracking/realtime_session.py` | Thumbnail save during detection loop; default report hook; `reports_dir` / `sightings_dir` constructor args |
| `src/cli/tracking_query.py` | New — CLI entry point |
| `tests/test_footage_reader.py` | New |
| `tests/test_sighting_builder.py` | New |
| `tests/test_historical_query.py` | New |
| `tests/test_report_generator.py` | New |
| `tests/test_roles_audit.py` | New |
| `tests/test_cli.py` | New (subprocess-based) |
| `specs/004-multicam-person-tracking/evidence/` | New dir with 4 documents |
| `specs/004-multicam-person-tracking/tasks.md` | T028–T040 marked `[X]` |

### How to Resume for Acceptance Session
```bash
cd "E:\British School"
.venv\Scripts\python.exe -m pytest tests/ -v
# Prepare cameras.yaml + users.yaml (see demo_script.md § 0)
# Enroll volunteer (see demo_script.md § 1)
# Run T041 sweep, fill evidence/threshold_tuning.md
# Run T042 3x, fill evidence/test_results.md
# After all acceptance tables are green: append Checkpoint 7 — M3 APPROVAL-READY.
```

---
