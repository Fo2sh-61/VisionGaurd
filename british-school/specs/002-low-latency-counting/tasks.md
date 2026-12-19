# Tasks: Low-Latency Single-Camera People Counting

**Branch**: `002-low-latency-counting` | **Generated**: 2026-03-11
**Input**: plan.md, spec.md, research.md, data-model.md, quickstart.md
**DVR**: `<private-ip>` | **User**: `admin` | **Password**: `NewTiger@2019`
**Model**: YOLOv8n → TensorRT FP16 engine (`yolov8n.engine`) | **Fallback**: CUDA (`yolov8n.pt`)

> **Tests**: Minimal inline smoke tests only — no separate test files. Each story phase ends with a quick manual validation step.

---

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (no shared file dependency)
- **[Story]**: User story this task belongs to (US1, US2, US3)
- File paths are relative to repo root

---

## Phase 1: Setup

**Purpose**: Bootstrap the POC package and pin dependencies.

- [x] T001 Create `poc/` directory and verify `yolov8n.pt` exists in `poc/` (copy from repo root `yolov8n.pt` if needed)
- [x] T002 Create `poc/requirements.txt` pinning: `ultralytics>=8.2`, `supervision>=0.21`, `opencv-python>=4.8`, `numpy`, `torch` (CUDA 12.7 — install separately via pytorch.org if not present); add comment block: `# Install: pip install -r requirements.txt`

---

## Phase 2: Foundational (Blocking Prerequisite)

**Purpose**: Centralise all runtime constants before any module references them.

**⚠️ CRITICAL**: `config.py` must exist before `reader.py`, `inference.py`, or `app.py` are written.

- [x] T003 Create `poc/config.py` — constants-only module (no functions, no imports) with the following values:
  ```python
  RTSP_URL         = "rtsp://REDACTED:REDACTED@<private-ip>:554/Streaming/Channels/702"
  FFMPEG_OPTIONS   = "rtsp_transport;tcp|fflags;nobuffer|flags;low_delay|max_delay;0|reorder_queue_size;0|stimeout;5000000"
  PT_MODEL         = "yolov8n.pt"
  ENGINE_MODEL     = "yolov8n.engine"
  CONFIDENCE       = 0.40
  INFER_IMGSZ      = 320
  LINE_Y_NORM      = 0.45
  FRAME_W          = 320
  FRAME_H          = 240
  INFERENCE_DEVICE = 0          # int required for TRT export; not "cuda"
  TRACK_BUFFER     = 45         # 3s at 15 fps — prevents premature track loss
  ```

**Checkpoint**: `python -c "import poc.config"` (or `cd poc && python -c "import config"`) must succeed with no errors.

> **Constitution Tier 0 gate** (Principle II): Before Phase 3 AI work begins, verify the raw RTSP stream is reachable with zero AI:
> ```python
> import os, cv2
> os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;tcp|fflags;nobuffer|stimeout;5000000"
> cap = cv2.VideoCapture("rtsp://REDACTED:REDACTED@<private-ip>:554/Streaming/Channels/702", cv2.CAP_FFMPEG)
> print("Stream open:", cap.isOpened()); cap.release()
> ```
> Expected: `Stream open: True`. If False, fix DVR connectivity before Phase 3.

---

## Phase 3: User Story 1 — Real-Time Live View with People Count Overlay (Priority: P1) 🎯 MVP

**Goal**: Operator sees a live annotated feed from Camera 07 within 5 seconds of launch. People count overlaid on frame. TRT engine compiled on first run, loaded from cache on subsequent runs. CUDA fallback if TRT unavailable.

**Independent Test**: Launch `python poc/app.py`. Within 5 seconds a cv2 window opens showing Camera 07 live. A "persons: N" label appears on the HUD. Console prints `[AI] Model ready. Runtime: tensorrt` (or `cuda` with a WARN line if TRT missing). Press `Q` to quit cleanly.

### Implementation for User Story 1

- [x] T004 [US1] Create `poc/reader.py` — implement `FrameReader` class:
  - `__init__`: set `self._frame = None`, `self._lock = threading.Lock()`, `self._running = False`
  - `start()`: set `os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"]` from `config.FFMPEG_OPTIONS`, launch `threading.Thread(target=self._run, daemon=True).start()`
  - `stop()`: set `self._running = False`
  - `get_frame() -> np.ndarray | None`: acquire lock, return copy of `self._frame`
  - `_run()`: outer reconnect loop — `while self._running`: call `cv2.VideoCapture(config.RTSP_URL, cv2.CAP_FFMPEG)`; on success drain 8 frames with `cap.grab()`; enter inner grab loop: `cap.grab()` → `cap.retrieve()` → resize to `(FRAME_W, FRAME_H)` if needed → swap `self._frame` under lock; on `cap.grab()` failure: release cap, print `[CAM] Disconnected — retrying in 3s`, `time.sleep(3)`, continue outer loop
  - Print `[CAM] Connecting...` before each `VideoCapture` and `[CAM] Connected. Streaming at ~15 fps` on first successful retrieve

- [x] T005 [US1] Create `poc/inference.py` — implement `InferenceEngine` class:
  - `_trt_available() -> bool` (module-level): instantiate `trt.Builder(trt.Logger(...))` to validate TRT, return False on any exception
  - `__init__`: run TRT startup flow (see plan.md Phase 1 → InferenceEngine section):
    - If `ENGINE_MODEL` exists → `YOLO(ENGINE_MODEL)`, set `self._runtime = "tensorrt"`
    - Elif `_trt_available()` → export with `YOLO(PT_MODEL).export(format="engine", half=True, imgsz=INFER_IMGSZ, device=INFERENCE_DEVICE)` → load engine → `self._runtime = "tensorrt"` (on export exception: warn, fall through to CUDA)
    - Else → `YOLO(PT_MODEL)`, `self._runtime = "cuda"`, print `[WARN] TensorRT not available — falling back to CUDA inference`
    - Print `[AI] Model ready. Runtime: {self._runtime}`
    - Init `self._reader = None`, `self._display_frame = None`, `self._lock = threading.Lock()`, `self._running = False`
  - `set_reader(reader)`: store reference
  - `start()` / `stop()`: thread lifecycle (daemon thread)
  - `get_display_frame() -> np.ndarray | None`: return latest annotated frame under lock
  - `_run()`: inference loop — `get_frame()` from reader → if None: write "Reconnecting..." placeholder to display slot, continue; else: `model.predict(frame, imgsz=INFER_IMGSZ, conf=CONFIDENCE, classes=[0], half=(self._runtime=="tensorrt"), verbose=False)` → draw top HUD bar (`Camera 07  [{runtime.upper()}]  persons: {len(detections)}`) and bottom bar (`IN: {in}  OUT: {out}  [R]=reset  [Q]=quit`) using `cv2.rectangle` + `cv2.putText` → swap display slot under lock
  - **Note**: ByteTrack and LineZone are added in Phase 4 (T008). In this phase, count displayed is instantaneous frame person count only.

- [x] T006 [US1] Create `poc/app.py` — `main()` entry point (main thread only — Windows Win32 constraint):
  ```python
  def main():
      reader = FrameReader(); engine = InferenceEngine()
      engine.set_reader(reader); reader.start(); engine.start()
      while True:
          frame = engine.get_display_frame()
          if frame is not None:
              cv2.imshow("Smart Campus AI — Camera 07  [Q=quit  R=reset]", frame)
          key = cv2.waitKey(1) & 0xFF
          if key == ord('q'):
              break
          if key == ord('r'):
              engine.reset_counts()   # no-op until T009 wires this
      reader.stop(); engine.stop(); cv2.destroyAllWindows()
  if __name__ == "__main__":
      main()
  ```
  Add imports: `from reader import FrameReader`, `from inference import InferenceEngine`, `import cv2`

- [ ] T007 [US1] Smoke test — run `cd poc && python app.py`:
  - Verify: cv2 window appears within 5 seconds showing Camera 07 live feed
  - Verify: console shows `[CAM] Connected` and `[AI] Model ready. Runtime: tensorrt` (or `cuda` + WARN)
  - Verify: HUD top bar shows `Camera 07 [TRT]` and person count updates as people move in frame
  - Verify: `Q` key closes window cleanly, no Python crash or traceback
  - Fix any import errors, path issues, or RTSP connection failures before proceeding

**Checkpoint**: Live feed visible. Person count overlaid. TRT or CUDA runtime confirmed. Story 1 complete.

---

## Phase 4: User Story 2 — Line-Crossing Entry/Exit Count (Priority: P2)

**Goal**: Persistent IN/OUT counters updated by ByteTrack + LineZone on every frame. `R` key resets both counters and reinitialises tracker + line zone.

**Independent Test**: Walk in front of Camera 07 and cross the horizontal midline. Verify IN increments on upward crossing, OUT on downward. Press `R` — both counters return to 0 within the next rendered frame.

### Implementation for User Story 2

- [x] T008 [US2] Extend `poc/inference.py` — wire ByteTrack and LineZone into `_run()`:
  - In `__init__` add: `self._count_in = 0`, `self._count_out = 0`, and call `self._init_tracker_and_zone()` helper
  - Add `_init_tracker_and_zone()`: `self._tracker = sv.ByteTrack(track_buffer=config.TRACK_BUFFER)` and `self._line_zone = sv.LineZone(start=sv.Point(0, config.FRAME_H // 2), end=sv.Point(config.FRAME_W, config.FRAME_H // 2))`
  - In `_run()` after `model.predict()`: `detections = sv.Detections.from_ultralytics(results[0])` → filter to class 0 → `detections = self._tracker.update_with_detections(detections)` → `crossed_in, crossed_out = self._line_zone.trigger(detections)` → `self._count_in += int(crossed_in.sum())` → `self._count_out += int(crossed_out.sum())`
  - Draw count line on frame: `cv2.line(frame, (0, FRAME_H//2), (FRAME_W, FRAME_H//2), (0, 255, 255), 1)`
  - Update HUD bottom bar to show actual `self._count_in` and `self._count_out` (replace instantaneous count from T005)
  - Implement `reset_counts()`: set `_count_in=0`, `_count_out=0`, call `_init_tracker_and_zone()` (reinit both — LineZone holds per-track state that must also clear)
  - Implement `get_counts() -> dict`: return `{"in": self._count_in, "out": self._count_out, "runtime": self._runtime}` (under lock)
  - Add `import supervision as sv` at top of file

- [ ] T009 [US2] Smoke test — relaunch `cd poc && python app.py`:
  - Walk toward camera and cross the yellow midline: verify IN increments
  - Walk away from camera crossing the line: verify OUT increments
  - Press `R`: verify both counters immediately show 0 in the HUD
  - Confirm no double-counting (same person counted once per crossing, not per frame)
  - If counts are reversed (IN/OUT swapped), swap `sv.Point` order in `_init_tracker_and_zone()` in `poc/inference.py`

**Checkpoint**: IN/OUT cumulative counts visible and accurate. R-reset working. Story 2 complete.

---

## Phase 5: User Story 3 — Graceful Recovery from Stream Interruption (Priority: P3)

**Goal**: If DVR connection drops, display shows "Reconnecting..." within 3 seconds. System auto-recovers within 10 seconds of DVR becoming reachable. IN/OUT counts preserved across reconnects.

**Independent Test**: With app running and counting active, disconnect the network to `<private-ip>` (or power-cycle DVR). Within 3 seconds: HUD shows "Reconnecting...". Restore network. Within 10 seconds: live feed resumes. IN/OUT counts unchanged from before disconnect.

### Implementation for User Story 3

- [x] T010 [US3] Verify `poc/reader.py` reconnect logic from T004 is complete — confirm:
  - Outer `while self._running` loop wraps each `VideoCapture` attempt
  - On `cap.grab()` failure: `cap.release()`, print `[CAM] Disconnected — retrying in 3s`, `time.sleep(3)`, continue
  - `get_frame()` returns `None` during disconnect (no stale frame)
  - If any of the above is incomplete or buggy, fix it in `poc/reader.py`

- [x] T011 [US3] Verify `poc/inference.py` "Reconnecting..." placeholder is complete from T005 — confirm:
  - When `get_frame()` returns `None`: write a black placeholder frame to `self._display_frame` with text `Reconnecting...  [CAM] <private-ip>` centered in white (`cv2.putText`)
  - IN/OUT counters are **not** reset on disconnect (counts preserved across reconnect)
  - ByteTrack is **not** reinitialised on reconnect (only on R-key reset)
  - If placeholder is incomplete, add it to `poc/inference.py`

- [ ] T012 [US3] Smoke test — disconnect validation (quick manual check):
  - Disable the network interface or firewall-block `<private-ip>` on the Windows machine
  - Verify: within 3 seconds, the cv2 window shows the black "Reconnecting..." frame
  - Re-enable network. Verify: feed resumes within 10 seconds, IN/OUT totals unchanged
  - If stimeout isn't triggering fast enough, confirm `stimeout;5000000` is in `FFMPEG_OPTIONS` in `poc/config.py`

**Checkpoint**: Auto-reconnect working. Counts survive disconnects. Story 3 complete.

---

## Phase 6: Polish & TRT Cache Validation

**Purpose**: Confirm engine caching behaviour and clean up any rough edges.

- [x] T013 [P] Validate TRT engine caching in `poc/inference.py` — if `yolov8n.engine` exists from T005/T007, delete it and relaunch: confirm compile message appears and engine is rebuilt; then relaunch again without deleting: confirm `[TRT] Loading cached engine` message and startup is <5 seconds (vs 2–8 min compile). If engine lives in the wrong directory, fix path in `poc/inference.py` so it resolves relative to `poc/` (use `os.path.dirname(__file__)` as base for both PT_MODEL and ENGINE_MODEL paths in `poc/config.py`)
- [x] T014 [P] Final stability run — run `cd poc && python app.py` for 30 minutes continuously; confirm no memory growth visible in Task Manager, no frame rate degradation, no crash; document observed FPS and latency in a `poc/RESULTS.md` note (1–3 lines)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — start immediately
- **Phase 2 (Foundational)**: Depends on Phase 1 — `config.py` BLOCKS all implementation tasks
- **Phase 3 (US1)**: Depends on Phase 2 — T004, T005, T006 can run in parallel after T003
- **Phase 4 (US2)**: Depends on Phase 3 completion (T007 smoke test passed)
- **Phase 5 (US3)**: Depends on Phase 3 completion — can overlap with Phase 4 if both reader + inference are complete
- **Phase 6 (Polish)**: Depends on all story phases complete

### Parallel Opportunities

```bash
# After T003 (config.py), these three run in parallel:
T004  poc/reader.py       (no dependency on inference.py or app.py)
T005  poc/inference.py    (no dependency on reader.py or app.py)
T006  poc/app.py          (imports reader + inference, but files can be stubbed)

# After T007 smoke test passes, these run in parallel:
T008  poc/inference.py    (extend existing file)
T010  poc/reader.py       (verify/fix existing file)

# Phase 6:
T013  TRT cache validation   (independent of T014)
T014  30-min stability run   (independent of T013)
```

---

## Implementation Strategy

### MVP (User Story 1 only)

1. T001 → T002 → T003 → T004 + T005 + T006 (parallel) → T007 smoke test
2. **STOP**: Live feed with person count is the full POC value — demo at this point if needed

### Full POC (All 3 Stories)

1. MVP above → T008 + T010 (parallel) → T009 + T012 smoke tests → T011 → T013 + T014

---

## Notes

- `RTSP_URL` in `poc/config.py` uses DVR IP `<private-ip>` (user-confirmed) with password `@` URL-encoded as `%40`
- `INFERENCE_DEVICE = 0` (integer) — ultralytics TRT export requires int, not `"cuda"` string
- `cv2.imshow` / `cv2.waitKey` MUST stay in `main()` — Windows Win32 message pump constraint
- ByteTrack `track_buffer=45` (3s at 15 fps) prevents premature track loss during slow movement
- Both `ByteTrack` AND `LineZone` must reinitialise on R-reset — LineZone holds independent per-track crossing state
- `.engine` file encodes RTX 2080 Ti GPU architecture (sm_75) — not portable to other GPU families
- First TRT compile: 2–8 minutes; subsequent loads: <1 second
