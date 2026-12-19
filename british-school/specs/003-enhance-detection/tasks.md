# Tasks: Enhance Detection, Reduce Latency & Cleanup

**Branch**: `003-enhance-detection`
**Input**: `specs/003-enhance-detection/plan.md`, `spec.md`, `data-model.md`, `research.md`
**Total tasks**: 7 (minimal — one config change, one download, one cleanup, four tests)

## Format: `[ID] [P?] [Story?] Description`

- **[P]**: Parallelizable (different files, no conflict)
- **[US1/2/3]**: Linked to user story from spec.md

---

## Phase 1: Setup — Safety Gate

**Purpose**: Confirm no active code references files marked for deletion before touching anything.

- [x] T001 Verify no active imports of deleted files — run `grep -r "stream_processor\|templates\|yolov8n" poc/app.py poc/inference.py poc/reader.py poc/config.py` and confirm zero matches. Only proceed if output is empty.

**Checkpoint**: Zero grep hits → safe to modify config and delete files.

---

## Phase 2: Model Swap + Cleanup

**Purpose**: Update config, download new model weights, remove all orphaned files.

⚠️ T001 must pass before T004. T002 and T003 can run in parallel.

- [x] T002 [P] Update `poc/config.py` — change `PT_MODEL = "yolov8n.pt"` → `"yolov8s.pt"` and `ENGINE_MODEL = "yolov8n.engine"` → `"yolov8s.engine"`
- [x] T003 [P] Download `yolov8s.pt` into `poc/` — run `python -c "from ultralytics import YOLO; YOLO('yolov8s.pt')"` from inside `poc/`. Confirm `poc/yolov8s.pt` exists (~22 MB).
- [x] T004 Delete all orphaned files (depends on T001 passing): `poc/stream_processor.py`, `poc/templates/` (full dir), `poc/yolov8n.pt`, `poc/yolov8n.engine` (if present), `e:/British School/yolov8n.pt`, `e:/British School/yolov8m.pt`

**Checkpoint**: `poc/config.py` updated, `poc/yolov8s.pt` present, orphaned files gone.

---

## Phase 3: User Story 1 — Detection Quality (Priority: P1)

**Goal**: YOLOv8s detects persons reliably — fewer missed detections than yolov8n.

**Independent Test**: Run `python app.py` from `poc/`, walk a person in front of the camera, observe bounding box appears consistently with track ID.

- [ ] T005 [US1] Smoke test — run `python app.py` from `poc/`, confirm: (a) console shows `[AI] Model ready. Runtime: tensorrt` or `cuda`, (b) bounding boxes appear on persons in frame within 3 seconds, (c) no import errors or missing-file warnings at startup. Pass if all three hold; note runtime in `poc/RESULTS.md`.

**Checkpoint**: Model loads, detections visible, app starts cleanly.

---

## Phase 4: User Story 2 — Latency & Display Stability (Priority: P2)

**Goal**: Display updates ≥10 times/second with no freeze >0.5 s.

**Independent Test**: Watch the live window for 5 minutes. Observe console FPS log every 5 s. No visible freeze events.

- [ ] T006 [US2] Sustained-run test — let the app run for 5 minutes. Verify: (a) FPS log in console shows ≥8 fps on every 5-second interval, (b) no display freeze >0.5 s, (c) IN/OUT counts accumulate without resetting unexpectedly. Record min/max FPS and any issues in `poc/RESULTS.md`.

**Checkpoint**: Stable display. FPS log confirms ≥8 fps sustained.

---

## Phase 5: User Story 3 — Clean File Layout (Priority: P3)

**Goal**: `poc/` contains only files used by the running application.

**Independent Test**: List `poc/` contents and verify each file maps to a clear active purpose.

- [x] T007 [US3] File layout check — run `ls poc/` (or `dir poc/`) and confirm the directory contains only: `app.py`, `config.py`, `inference.py`, `reader.py`, `requirements.txt`, `yolov8s.pt`, `run.bat`, `RESULTS.md`, `__pycache__/`, and optionally `yolov8s.engine` (auto-generated). Confirm `stream_processor.py`, `templates/`, and any `.engine` or `.pt` for the old model are absent. Record result in `poc/RESULTS.md`.

**Checkpoint**: All three user stories verified. Update `checkpoints.md` with new checkpoint.

---

## Dependencies & Execution Order

```
T001 (safety grep)
  ├── T002 [P] (config update)    ─┐
  ├── T003 [P] (download model)   ─┤─► T004 (delete orphans)
  └── T004 (delete orphans)         │
                                    ▼
                                 T005 (US1 smoke test)
                                    │
                                 T006 (US2 sustained run)
                                    │
                                 T007 (US3 file check)
```

- T002 and T003 are independent — run at the same time.
- T004 requires T001 to confirm zero grep hits first.
- Tests run sequentially — each builds on the previous run.

---

## Implementation Strategy

**MVP** (minimum to validate the upgrade):
1. T001 → T002 + T003 → T004 → T005
4. If T005 passes: upgrade is functionally complete.

**Full validation** (all stories verified):
1. Complete T001–T007 in order.
2. Fill `poc/RESULTS.md` with FPS numbers and cleanup confirmation.
3. Save checkpoint.
