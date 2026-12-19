# Implementation Plan: Constrained Multi-Camera Person Tracking

**Branch**: `004-multicam-person-tracking` | **Date**: 2026-04-20 | **Spec**: [spec.md](spec.md)

---

## Summary

A controlled re-identification feature with two operating modes:

- **Real-Time Mode** (primary demo feature): live camera feeds displayed side by side in a single window, bounding box + confidence label drawn on the enrolled person within ≤2 seconds of detection, live sighting log with audio beep on confirmed match, PDF report generated at session end.
- **Historical Search Mode**: retrospective footage search over a time window, progress indicator throughout, same PDF report at completion.

Camera sources: local webcam (device index), IP camera (RTSP URL), or DVR channel (RTSP URL). Operator selects from a pre-configured list or enters a source directly at runtime.

**Technical approach**: Adapt and promote the proven OSNet AIN body matcher (poc2) and YuNet+ArcFace face matcher (poc1). Reuse poc2's threaded reader + cv2 display pattern. Add enrollment-first matching, camera source abstraction, audio alert, and PDF report generation on top.

**Design principle**: Maximum reuse of validated poc code. Minimum new code. Maximum demo impact.

---

## Technical Context

**Language/Version**: Python 3.10+
**Primary Dependencies**: ultralytics ≥8.2 (YOLOv8), torchreid (OSNet AIN), opencv-python ≥4.8, torch (CUDA 12.7), reportlab (PDF), pyyaml, numpy, supervision ≥0.21
**Storage**: Filesystem — `.pkl` enrollment gallery, `.jsonl` audit log, `.jpg` thumbnails, `.pdf` reports (all in `data/`, git-ignored)
**Testing**: pytest (mini-test per task, integration test per milestone checkpoint)
**Target Platform**: Windows 11 / Ubuntu 22.04, NVIDIA GPU (CUDA 12.7+)
**Project Type**: CLI tool + Python library modules + cv2 display window
**Performance Goals**: Real-time detection latency ≤ 2 seconds end-to-end; historical mode scales with window length
**Constraints**: Max 3 cameras; enrolled persons only; single session/query at a time
**Scale/Scope**: POC — 2–3 cameras, 5–10 enrolled persons

---

## Constitution Check

| Principle | Status | Notes |
|-----------|--------|-------|
| § 2 Scope Boundary | ✅ PASS | Multi-camera tracking (2–3 cameras) explicitly in scope; no campus-wide claims |
| § 3 Approval-First | ✅ PASS | Controlled demo, honest confidence scores, scripted demo in spec § 17, real-time mode maximizes demo impact |
| § 4 POC Recovery | ✅ PASS | poc2 failures documented in research.md D-009; only `body_reid.py` and reader pattern promoted |
| § 5 Roadmap Gate | ⚠️ PRE-CONDITION | Phase B (this feature) MUST NOT begin implementation until Phase A (poc1 face attendance) passes Appendix G gate |
| § 8 Architecture | ✅ PASS | 12 single-responsibility modules; display and detection separated; no business logic in CLI layer |
| § 10 Multi-Cam Governance | ✅ PASS | Camera pair documented, confidence + time-window thresholds externalized, false continuity prevention in re-ID engine |
| § 12 Scale-Aware | ✅ PASS | Camera count driven by config, no hardcoded counts, source type abstracted |
| § 13 Security | ✅ PASS | Two roles, biometric data in `data/` (git-ignored), no hardcoded secrets, pre-flight camera validation |
| § 14 Reliability | ✅ PASS | ≥80% TP, ≤10% FP, 3 consecutive demo runs, ≤2s latency target in AC-011 |
| § 17 Code Quality | ✅ PASS | Named modules, all thresholds in YAML config, no magic numbers |

**⚠ Gate condition**: Verify poc1 passes Appendix G before starting Milestone 1.

---

## Project Structure

### Documentation

```text
specs/004-multicam-person-tracking/
├── spec.md
├── plan.md              ← This file
├── research.md
├── data-model.md
├── contracts/
│   └── cli-contract.md
├── quickstart.md
├── tasks.md             ← /speckit.tasks output (next step)
├── checklists/
│   └── requirements.md
└── evidence/            ← Created in Milestone 3
    ├── test_results.md
    ├── threshold_tuning.md
    ├── demo_script.md
    └── assumptions.md
```

### Source Code

```text
src/
├── tracking/
│   ├── __init__.py
│   ├── camera_source.py      # CameraSource abstraction (webcam/IP/DVR), validate()
│   ├── body_matcher.py       # Promoted from poc2/body_reid.py (OSNet AIN)
│   ├── face_matcher.py       # Promoted from poc1/face_utils.py (YuNet+ArcFace)
│   ├── reid_engine.py        # Combined face+body scoring, margin-based matching
│   ├── detector.py           # YOLOv8 person detection on single frames
│   ├── enroll_db.py          # Enrolled person profile loader/writer
│   ├── realtime_session.py   # Real-Time Mode orchestrator
│   ├── display.py            # cv2 multi-camera side-by-side window + overlay
│   ├── alert.py              # Audio beep (platform-aware, non-blocking)
│   ├── footage_reader.py     # Seekable RTSP / clip reader for Historical Mode
│   ├── historical_query.py   # Historical Mode orchestrator
│   ├── sighting_builder.py   # Deduplication, sort, UNCERTAIN split
│   ├── report_generator.py   # reportlab PDF Movement Tracking Report
│   ├── roles.py              # Operator/Admin role enforcement
│   └── audit_logger.py       # Append-only JSONL audit log
└── cli/
    └── tracking_query.py     # Entry point: realtime, query, enroll, list-*

tests/
├── fixtures/                 # Test images and clips
├── test_camera_source.py
├── test_body_matcher.py
├── test_face_matcher.py
├── test_reid_engine.py
├── test_detector.py
├── test_realtime_session.py
├── test_display.py
├── test_footage_reader.py
├── test_historical_query.py
├── test_sighting_builder.py
├── test_report_generator.py
└── test_roles_audit.py

config/
├── tracking_config.yaml          # Thresholds, latency targets, sampling rates
├── cameras.yaml                  # Pre-configured sources (git-ignored live copy)
├── cameras.yaml.template         # Schema template (committed, no credentials)
├── users.yaml                    # Role assignments (git-ignored live copy)
└── users.yaml.template           # Schema template

data/                             # ALL git-ignored
├── enrolled/
├── sightings/
├── audit/
└── reports/

poc1/                             # UNCHANGED — reference only
poc2/                             # UNCHANGED — reference only
```

---

## Complexity Tracking

No constitution violations. All deviations avoided by design.

---

## Milestone 1 — Foundation: Re-ID Engine + Camera Abstraction

**Goal**: Validated re-ID engine (face + body), camera source abstraction handling all three input types, and enrollment database. Nothing streams yet — this is the engine every later module calls.

**Checkpoint criteria**: Re-ID engine correctly identifies same enrolled person from an image crop with ≥80% accuracy and rejects a different person. All three camera source types open without error. All config externalized to YAML.

---

### Task 1.1 — Project skeleton + configuration

Create `src/tracking/__init__.py`, `src/cli/__init__.py`. Write `config/tracking_config.yaml` with all thresholds, latency targets, display settings, and sampling rates. Write `config/cameras.yaml.template` and `config/users.yaml.template`. Add `data/` to `.gitignore`.

**Mini-test**:
```python
# tests/test_config.py
import yaml
cfg = yaml.safe_load(open("config/tracking_config.yaml"))
assert cfg["thresholds"]["cross_camera_match"] == 0.48
assert cfg["realtime"]["target_latency_ms"] == 2000
assert cfg["query"]["max_cameras"] == 3
```

---

### Task 1.2 — camera_source.py (webcam / IP camera / DVR)

`CameraSource` dataclass: `source_type`, `source_value`, `display_name`, `camera_id`. Method `open() -> cv2.VideoCapture` handles all three types uniformly using poc2's RTSP FFmpeg options. Method `validate() -> (bool, str)` opens+closes and returns reachability result — called before every session/query.

**Mini-test**:
```python
# tests/test_camera_source.py
from tracking.camera_source import CameraSource
# Webcam
cam = CameraSource(source_type="webcam", source_value=0, display_name="Test Webcam")
ok, err = cam.validate()
# If no webcam: ok=False with clear error message — not a crash
assert isinstance(ok, bool) and isinstance(err, str)

# Invalid RTSP — must return False with message, not raise
cam2 = CameraSource(source_type="ip_camera",
                    source_value="rtsp://0.0.0.0:554/invalid",
                    display_name="Bad Cam")
ok2, err2 = cam2.validate()
assert ok2 is False
assert len(err2) > 0
```

---

### Task 1.3 — body_matcher.py (promoted from poc2/body_reid.py)

Copy `poc2/body_reid.py` → `src/tracking/body_matcher.py`. Remove live-stream and threading coupling. Expose `extract_crop(crop: np.ndarray) -> np.ndarray | None`. Keep OSNet AIN model, GPU lock, batch method.

**Mini-test**:
```python
# tests/test_body_matcher.py
import cv2, numpy as np
from tracking.body_matcher import BodyMatcher
m = BodyMatcher()
crop = cv2.imread("tests/fixtures/person_crop.jpg")
emb = m.extract_crop(crop)
assert emb is not None and emb.shape == (512,)
assert abs(np.linalg.norm(emb) - 1.0) < 1e-4
```

---

### Task 1.4 — face_matcher.py (promoted from poc1/face_utils.py)

Copy `poc1/face_utils.py` → `src/tracking/face_matcher.py`. Remove attendance-specific logic. Expose `embed_face(image: np.ndarray) -> np.ndarray | None`.

**Mini-test**:
```python
# tests/test_face_matcher.py
import cv2, numpy as np
from tracking.face_matcher import FaceMatcher
m = FaceMatcher()
img = cv2.imread("tests/fixtures/face_reference.jpg")
emb = m.embed_face(img)
assert emb is not None and emb.shape == (512,)
# Same person similarity
img2 = cv2.imread("tests/fixtures/face_same_person.jpg")
assert float(np.dot(emb, m.embed_face(img2))) > 0.6
```

---

### Task 1.5 — enroll_db.py

Load `data/enrolled/profiles.pkl`. `enroll_person()` extracts embeddings from reference images and serializes. `load_profiles()` and `get_profile(id)` for lookup.

**Mini-test**:
```python
# tests/test_enroll_db.py
from tracking.enroll_db import enroll_person, get_profile
import tempfile, pathlib
with tempfile.TemporaryDirectory() as d:
    db = pathlib.Path(d) / "profiles.pkl"
    pid = enroll_person("Test Person", "Teacher", "Science", "ST-001",
                        face_images=["tests/fixtures/face_reference.jpg"],
                        body_images=["tests/fixtures/person_crop.jpg"],
                        db_path=db, operator="admin")
    p = get_profile(pid, db_path=db)
    assert p.name == "Test Person"
    assert len(p.face_embeddings) > 0 and len(p.body_embeddings) > 0
```

---

### Task 1.6 — reid_engine.py + detector.py

`PersonDetector`: YOLOv8s, class=person only, GPU inference, returns list of xyxy boxes above YOLO confidence threshold.

`ReIDEngine.score_person(crop, profile) -> (float, str)`: face embedding (if face visible + quality sufficient) as primary; body embedding as fallback; `final = max(face_sim, 0.85 × body_sim)`; margin check (best − second_best < MATCH_MARGIN → UNCERTAIN regardless of score); map to label.

**Mini-test**:
```python
# tests/test_reid_engine.py
import cv2
from tracking.reid_engine import ReIDEngine
from tracking.enroll_db import load_profiles
engine = ReIDEngine()
profiles = load_profiles()
same  = cv2.imread("tests/fixtures/same_person_crop.jpg")
other = cv2.imread("tests/fixtures/different_person_crop.jpg")
s1, l1 = engine.score_person(same, profiles[0])
s2, l2 = engine.score_person(other, profiles[0])
assert s1 >= 0.48, f"Same-person score too low: {s1:.3f}"
assert s2 < 0.48,  f"Different-person score too high: {s2:.3f}"

# tests/test_detector.py
from tracking.detector import PersonDetector
det = PersonDetector()
frame = cv2.imread("tests/fixtures/frame_with_person.jpg")
assert len(det.detect_persons(frame)) >= 1
assert len(det.detect_persons(cv2.imread("tests/fixtures/empty_corridor.jpg"))) == 0
```

---

### ✅ Checkpoint M1

Write to `checkpoints.md`:
- Branch: `004-multicam-person-tracking`
- Modules complete: camera_source, body_matcher, face_matcher, enroll_db, detector, reid_engine
- Test command: `pytest tests/test_camera_source.py tests/test_body_matcher.py tests/test_face_matcher.py tests/test_enroll_db.py tests/test_detector.py tests/test_reid_engine.py -v`
- Enrolled persons: (list profile IDs)
- Config: `config/tracking_config.yaml`
- To resume: activate venv → run tests → confirm all pass → proceed to Milestone 2

---

## Milestone 2 — Real-Time Mode (Primary Demo Feature)

**Goal**: Live camera feeds displayed side by side; bounding box + confidence label on detected person appearing within ≤2 seconds; live sighting log with audio beep on confirmed match; PDF report at session end. This is the feature that wins stakeholder approval.

**Checkpoint criteria**: Open 2 cameras (e.g., webcam + IP cam), start a session, walk in front — bounding box and log entry appear within ≤2s, beep heard. Stop session — PDF generated with sightings from both cameras.

---

### Task 2.1 — display.py (multi-camera cv2 window)

`TrackingDisplay`: manages a single named cv2 window. `update(frames: dict[str, np.ndarray], sightings: list[Sighting])`: draws bounding box + confidence label on each frame where person detected, stitches all frames side-by-side with `np.hstack` after padding to equal height, calls `cv2.imshow`. Each frame labeled with camera display name at top.

Display also shows a live sighting log text overlay in a sidebar panel: last N sightings listed with camera, timestamp, score.

**Mini-test**:
```python
# tests/test_display.py
import cv2, numpy as np
from tracking.display import TrackingDisplay
d = TrackingDisplay(window_name="test")
# Create two dummy frames
f1 = np.zeros((480, 640, 3), dtype=np.uint8)
f2 = np.zeros((480, 640, 3), dtype=np.uint8)
combined = d.build_frame({"cam1": f1, "cam2": f2}, sightings=[])
assert combined.shape[1] > 640   # wider than a single frame (hstacked)
assert combined.shape[0] == 480
```

---

### Task 2.2 — alert.py (audio beep, non-blocking)

`AlertManager.beep()`: platform-aware audio beep in a daemon thread. Windows: `winsound.Beep(freq, duration)`. Linux: `os.system("printf '\\a'")`. Never blocks the display loop.

**Mini-test**:
```python
# tests/test_alert.py
from tracking.alert import AlertManager
import threading
a = AlertManager()
# Beep must return immediately (non-blocking)
import time
t0 = time.time()
a.beep()
assert time.time() - t0 < 0.05  # returns in <50ms
```

---

### Task 2.3 — realtime_session.py (Real-Time Mode orchestrator)

`RealtimeSession`: starts one `CameraReader` thread per source (adapted from poc2's `reader.py` pattern). Main loop: read latest frames → `detector.detect_persons` → `reid_engine.score_person` per crop → emit `Sighting` events → update display → check for audio alert trigger. Runs until `stop()` called or timeout. Single-session lock via module-level `threading.Lock()`. Role check at start. Audit log written at session end.

Latency measurement: timestamp when person enters frame vs. when sighting event is emitted. Logged to system log for validation against ≤2s target.

**Mini-test**:
```python
# tests/test_realtime_session.py
from tracking.realtime_session import RealtimeSession, SessionBusyError
import threading, time

# Session starts and stops cleanly
session = RealtimeSession()
t = threading.Thread(target=lambda: session.run(mock_sources, mock_profile))
t.daemon = True; t.start()
time.sleep(0.5)
session.stop()
t.join(timeout=3)
assert not t.is_alive()

# Concurrent session rejected
session2 = RealtimeSession()
with pytest.raises(SessionBusyError):
    session2.run(...)   # while session is running
```

---

### Task 2.4 — End-to-end real-time test (≤2s latency validation)

Run a timed test: enroll 1 person, open webcam, walk in front. Measure time from frame capture to sighting event emission. Assert ≤2000ms for ≥80% of detections.

**Mini-test** (manual + automated):
```python
# tests/test_realtime_latency.py
# Uses a pre-recorded video played as a virtual camera source
# Measures timestamp of first detection relative to frame timestamp
# Assert median detection latency <= 2000ms
```

---

### Task 2.5 — Session-end PDF trigger

On `session.stop()`, pass collected sightings to `report_generator.generate_report()`. Save PDF to `data/reports/<session_id>.pdf`. Write audit log entry. Print JSON summary to stdout.

**Mini-test**:
```python
# Covered by integration of realtime_session + report_generator
# Assert PDF exists after mock session with 2 sightings
```

---

### ✅ Checkpoint M2

Write to `checkpoints.md`:
- Branch: `004-multicam-person-tracking`
- Modules complete: all M1 + display, alert, realtime_session, report_generator (partial — full report in M3)
- Real-time demo verified: cameras open, bounding box visible, beep heard, PDF generated
- Latency measured: (record actual median latency from Task 2.4)
- Camera sources tested: (list which types were tested: webcam/IP/DVR)
- Test command: `pytest tests/ -v`
- To resume: activate venv → `pytest tests/ -v` → all pass → proceed to Milestone 3

---

## Milestone 3 — Historical Mode + Full Report + Demo Hardening

**Goal**: Historical search mode fully working. Professional PDF report complete (identity header, movement timeline, route summary, UNCERTAIN section, metadata footer). Both modes demoed 3 consecutive times passing all Appendix H promotion gates. Evidence package assembled.

**Checkpoint criteria**: Feature is approval-ready. All Appendix H gates pass. Demo script rehearsed and repeatable.

---

### Task 3.1 — footage_reader.py

Seekable footage reader. RTSP time-seek for DVRs (Hikvision format). Local clip fallback. Yields `(datetime, np.ndarray)` at 1fps.

**Mini-test**:
```python
# tests/test_footage_reader.py
from tracking.footage_reader import FootageReader
from datetime import datetime
frames = list(FootageReader().iter_frames_clip(
    "tests/fixtures/test_clip_30s.mp4",
    datetime(2026,4,20,8,0,0), datetime(2026,4,20,8,0,30), fps=1))
assert len(frames) >= 25
assert frames[0][0] < frames[-1][0]  # ascending timestamps
```

---

### Task 3.2 — historical_query.py + sighting_builder.py

`HistoricalQuery.run()`: per-camera footage scan, detector + reid_engine per frame, collects raw detections, single-query lock, progress indicator to stderr, passes to `sighting_builder`.

`SightingBuilder.build()`: merge consecutive detections (5s gap), sort chronologically, split confirmed vs UNCERTAIN, save thumbnails.

**Mini-test**:
```python
# tests/test_historical_query.py
# Positive: scan clip with enrolled person → ≥1 confirmed sighting
# Negative: scan clip without enrolled person → 0 confirmed sightings

# tests/test_sighting_builder.py
from tracking.sighting_builder import SightingBuilder
raw = [make_raw("cam-a", t=08:14:00, score=0.82),
       make_raw("cam-a", t=08:14:02, score=0.79),   # merge (gap < 5s)
       make_raw("cam-b", t=08:17:30, score=0.65),
       make_raw("cam-a", t=08:20:00, score=0.35)]    # UNCERTAIN
confirmed, uncertain = SightingBuilder().build(raw, query_id="test")
assert len(confirmed) == 2   # cam-a merged + cam-b
assert len(uncertain) == 1
assert confirmed[0].timestamp < confirmed[1].timestamp
assert confirmed[0].confidence_label == "HIGH"
```

---

### Task 3.3 — report_generator.py (complete PDF)

Full 5-section reportlab PDF:
1. Identity header: profile photo, name, role/dept, staff/student ID
2. Movement timeline: camera → timestamp → thumbnail → score + label (PRIMARY content)
3. Route summary: plain-language narrative ("First seen at … at …, then …")
4. Uncertain Sightings: grey-background section, UNCERTAIN label, below-threshold entries
5. Metadata footer: operator, query time, cameras, time window, session/query ID

**Mini-test**:
```python
# tests/test_report_generator.py
from tracking.report_generator import ReportGenerator
import tempfile, pathlib
with tempfile.TemporaryDirectory() as d:
    out = pathlib.Path(d) / "report.pdf"
    ReportGenerator().generate_report(
        mock_query(), mock_person(), mock_sightings(3), mock_sightings(1), out)
    assert out.exists() and out.stat().st_size > 5_000
```

---

### Task 3.4 — CLI entry point (tracking_query.py)

Wires all modules. Commands: `realtime`, `query`, `enroll`, `list-persons`, `list-cameras`, `validate-camera`. Argument validation, progress to stderr, JSON summary to stdout, exit codes per contract.

**Mini-test**:
```python
# tests/test_cli.py (subprocess)
import subprocess
r = subprocess.run(["python", "src/cli/tracking_query.py", "list-persons"],
                   capture_output=True, text=True)
assert r.returncode == 0

r2 = subprocess.run(["python", "src/cli/tracking_query.py", "query",
                     "--person-id", "invalid", "--cameras", "0",
                     "--start", "2026-04-20 08:00:00",
                     "--end",   "2026-04-20 09:00:00"],
                    capture_output=True, text=True)
assert r2.returncode == 2
```

---

### Task 3.5 — Confidence threshold tuning + demo repeatability

Run controlled test: enrolled person walks through 2 cameras. Sweep threshold 0.40–0.65. Select value achieving TP ≥ 80% and FP ≤ 10%. Update `tracking_config.yaml`. Document in `evidence/threshold_tuning.md`.

Run full demo script (spec § 17) 3 consecutive times — Real-Time Mode first, then Historical Mode with same footage. Record results in `evidence/test_results.md`.

**Mini-test** (the test IS the demo run):
```
Run 1: TP%, FP%, latency p50
Run 2: TP%, FP%, latency p50
Run 3: TP%, FP%, latency p50
Acceptance: all 3 PASS (TP ≥ 80%, FP ≤ 10%, latency ≤ 2s for real-time)
```

---

### Task 3.6 — Evidence package

Create `specs/004-multicam-person-tracking/evidence/`:
- `test_results.md`: accuracy rates, demo conditions, enrolled persons, cameras used
- `threshold_tuning.md`: sweep results, selected value, rationale
- `demo_script.md`: step-by-step operator instructions — reproducible on demand
- `assumptions.md`: controlled-scenario limitations, honest stakeholder disclosure

**Mini-test**: all files exist and non-empty, each contains required headers.

---

### ✅ Checkpoint M3 — Approval-Ready

Write to `checkpoints.md`:
- Status: APPROVAL-READY
- All Appendix H gates: PASS (document each)
- TP rate: X% | FP rate: X% | Real-time latency p50: Xms
- Config threshold: X.XX
- Demo run count: 3 consecutive PASS
- Evidence: `specs/004-multicam-person-tracking/evidence/`
- Demo script: `evidence/demo_script.md`
- To reproduce: follow `evidence/demo_script.md` exactly

---

## Appendix H Gate Mapping

| Gate Criterion | Milestone | Task |
|----------------|-----------|------|
| Camera pair + spatial relationship documented | M1 | 1.1 (cameras.yaml) |
| Correct continuity rate ≥ 80% on test route | M3 | 3.5 |
| False continuity rate ≤ 10% on test route | M3 | 3.5 |
| Handoff confidence scores visible in demo | M2 | 2.1 (display overlay) |
| At least one rejected false-link shown | M3 | 3.5 (anti-demo) |
| Re-ID threshold + transit window externalized | M1 | 1.1 (tracking_config.yaml) |
| Real-time latency ≤ 2s | M2 | 2.4 |
| Phase A still functional (no regression) | Pre-M1 | Gate condition |
| Demo run 3 consecutive times without failure | M3 | 3.5 |
| Assumptions and limitations documented | M3 | 3.6 |

---

## Risk Register

| Risk | Impact | Mitigation |
|------|--------|------------|
| DVR RTSP time-seek unsupported on school hardware | High | Fallback to local clip; test Task 3.1 early |
| Real-time latency > 2s on demo hardware | High | Use 320px inference, frame-skip under load; measure in Task 2.4 before M3 |
| Phase A (poc1) not yet passing gate when work starts | High | Constitution gate — do not start M1 until confirmed |
| OSNet cosine scores low at 320p (known from poc2) | High | poc2 thresholds already tuned for this; use as starting point |
| Audio beep not working on demo machine | Low | Test alert.py on demo hardware in Task 2.2; fallback: visible flash only |
