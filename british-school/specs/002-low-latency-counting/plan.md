# Implementation Plan: Low-Latency Single-Camera People Counting

**Branch**: `002-low-latency-counting` | **Date**: 2026-03-11 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/002-low-latency-counting/spec.md`

---

## Summary

Build a single-camera real-time people counting application for Camera 07 (DVR channel 702). The system reads an RTSP H.265 sub-stream (~15 fps), runs YOLOv8n inference via a TensorRT FP16 engine (with CUDA fallback), tracks persons with ByteTrack, counts line crossings with supervision LineZone, and displays the live annotated feed in a local cv2 window. Three threads: a dedicated RTSP reader, an inference engine, and the main display thread (required on Windows).

---

## Technical Context

**Language/Version**: Python 3.10+
**Primary Dependencies**: ultralytics ≥8.2, supervision ≥0.21, opencv-python ≥4.8, numpy, torch (CUDA 12.7)
**Storage**: Single `.engine` file cached to disk (TensorRT compiled model)
**Testing**: Manual acceptance testing against success criteria SC-001 through SC-009
**Target Platform**: Windows 11, local machine, cv2 window display
**Project Type**: Desktop application (headless inference + local GUI window)
**Performance Goals**: ≤2s display latency; ≤13% frame drop; ≤5ms inference per frame (TRT FP16)
**Constraints**: 8GB VRAM (RTX 2080 Ti); single camera; ~15 fps input stream
**Scale/Scope**: 1 camera, 1 operator, POC phase

---

## Constitution Check

*GATE: Verified against constitution v1.0.0 — 2026-03-11*

| Principle | Gate | Status |
|---|---|---|
| I. Latency & Frame Integrity | Reader thread decoupled from inference; `cap.grab()` loop; ≤2s latency target | ✅ Pass — FrameReader thread + grab() loop; inference never blocks reader |
| II. Incremental AI Complexity | Tier 1 (1 camera, 1 feature) before any multi-camera work | ✅ Pass — POC is single camera, people counting only |
| III. GPU-First Inference | TRT FP16 preferred; `trt.Builder` check; `device=0`; `half=True` | ✅ Pass — TRT startup flow uses Builder check; device=0; half=True |
| IV. Single Responsibility | reader.py, inference.py, app.py each have one job; display on main thread | ✅ Pass — 3 modules, 3 jobs; imshow in main() |
| V. Observability | FPS logged every 5s; reconnect indicator; degraded-mode fallback | ✅ Pass — FPS print in inference loop; placeholder on disconnect; CUDA fallback |

*Post-design re-check*: All 5 principles satisfied. No Complexity Tracking entries required.

---

## Project Structure

### Documentation (this feature)

```text
specs/002-low-latency-counting/
├── plan.md          ← this file
├── research.md      ← Phase 0 output
├── data-model.md    ← Phase 1 output
├── quickstart.md    ← Phase 1 output
└── tasks.md         ← Phase 2 output (/speckit.tasks)
```

### Source Code

```text
poc/
├── app.py           # Entry point: main() — display loop, keypress, thread init
├── config.py        # All constants: RTSP URL, thresholds, geometry, paths
├── reader.py        # FrameReader class — dedicated grab() thread
└── inference.py     # InferenceEngine class — TRT/CUDA model + ByteTrack + LineZone
```

**Structure Decision**: Single flat project inside `poc/`. Four modules with clear single responsibilities. No subdirectories needed at POC scale. No contracts/ directory — this is a local desktop app with no external API surface.

---

## Complexity Tracking

No constitution violations. No complexity justification required.

---

## Phase 0: Research

**Status**: Complete. See [research.md](research.md).

Key findings:
- TRT FP16 at imgsz=320 delivers **2–3.5ms** inference vs 4–6ms for PyTorch CUDA FP16 (1.5–2.5× speedup at batch=1)
- `grab()` loop + `fflags;nobuffer` + `flags;low_delay` are the most effective RTSP latency reduction tools
- TRT availability check must instantiate `trt.Builder` — bare `import tensorrt` is unreliable on Windows (DLL version mismatches)
- `device=0` (int) required for TRT export, not `"cuda"` (string)
- ultralytics ≥8.1 targets TRT 10.x; TRT 8 requires `opset=16` in export call
- `cv2.imshow` must run on the main thread on Windows (Win32 message pump constraint)
- ByteTrack AND LineZone must both reinitialise on count reset to prevent stale crossing events

---

## Phase 1: Design

### Threading Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│  Main Thread (Windows GUI required)                             │
│  display_slot → cv2.imshow() → cv2.waitKey(1) → keypress       │
└──────────────────────────────┬──────────────────────────────────┘
                               │ reads display_slot
┌──────────────────────────────▼──────────────────────────────────┐
│  InferenceEngine Thread                                          │
│  raw_slot → YOLO.predict() → ByteTrack → LineZone → draw HUD   │
│  → display_slot                                                  │
└──────────────────────────────┬──────────────────────────────────┘
                               │ reads raw_slot
┌──────────────────────────────▼──────────────────────────────────┐
│  FrameReader Thread                                              │
│  cap.grab() loop → cap.retrieve() → resize → raw_slot           │
└─────────────────────────────────────────────────────────────────┘
```

### Module Contracts

#### `config.py` — Constants only, no functions

```python
RTSP_URL         = "rtsp://REDACTED:REDACTED@<private-ip>:554/Streaming/Channels/702"
INFERENCE_DEVICE = 0              # int required for TRT export — do NOT use "cuda" string
PT_MODEL         = "yolov8n.pt"
ENGINE_MODEL     = "yolov8n.engine"
CONFIDENCE       = 0.40
INFER_IMGSZ      = 320
LINE_Y_NORM      = 0.45          # counting line at 45% frame height
FRAME_W          = 320
FRAME_H          = 240
FFMPEG_OPTIONS   = "rtsp_transport;tcp|fflags;nobuffer|flags;low_delay|max_delay;0|reorder_queue_size;0|stimeout;5000000"
```

#### `reader.py` — FrameReader

Single responsibility: maintain a fresh raw frame slot from the RTSP stream.

```python
class FrameReader:
    def start(self) -> None
    def stop(self) -> None
    def get_frame(self) -> np.ndarray | None   # latest BGR frame or None if disconnected
```

Internal loop:
1. `cap.grab()` in a tight loop (no decode overhead)
2. `cap.retrieve()` every iteration to decode the latest frame
3. Resize to `(FRAME_W, FRAME_H)` if needed
4. Swap reference in raw slot under lock
5. Auto-reconnect with 3s backoff on failure; drain 8 frames on connect

#### `inference.py` — InferenceEngine

Single responsibility: consume raw frames, produce annotated display frames and counts.

```python
class InferenceEngine:
    def __init__(self) -> None        # TRT load/compile/fallback, tracker + line zone init
    def start(self) -> None
    def stop(self) -> None
    def set_reader(self, reader: FrameReader) -> None
    def get_display_frame(self) -> np.ndarray | None
    def reset_counts(self) -> None    # resets count_in=0, count_out=0, new ByteTrack, new LineZone
    def get_counts(self) -> dict      # {"in": int, "out": int, "runtime": str}
```

TRT startup flow:
```
.engine exists?  YES → load engine → runtime="tensorrt"
                 NO  → trt_available()?   # uses trt.Builder check, not just import
                          YES → export(device=0, half=True, imgsz=320)
                                → success? → load engine → runtime="tensorrt"
                                → fail?   → warn → load .pt → runtime="cuda"
                          NO  → warn → load .pt → runtime="cuda"
```

TRT availability check (research-confirmed pattern — `import tensorrt` alone is insufficient on Windows):
```python
def _trt_available() -> bool:
    try:
        import tensorrt as trt
        _ = trt.Builder(trt.Logger(trt.Logger.WARNING))
        return True
    except Exception:
        return False
```

Inference loop per frame:
```
get_frame() → predict() → sv.Detections → ByteTrack → LineZone.trigger()
→ count_in/out update → draw boxes + HUD → display_slot update
```

Count reset:
```python
self._count_in  = 0
self._count_out = 0
self._tracker   = sv.ByteTrack(track_buffer=45)   # clears stale track identities
self._line_zone = sv.LineZone(...)                  # clears per-track crossing state
# Both must reinit — LineZone holds per-track crossing history independently of ByteTrack
```

#### `app.py` — Entry Point (main thread)

```python
def main():
    reader = FrameReader()
    engine = InferenceEngine()
    engine.set_reader(reader)
    reader.start()
    engine.start()

    while True:
        frame = engine.get_display_frame()
        if frame is not None:
            cv2.imshow("Smart Campus AI — Camera 07  [Q=quit  R=reset]", frame)
        key = cv2.waitKey(1) & 0xFF
        if key == ord('q'):
            break
        if key == ord('r'):
            engine.reset_counts()

    reader.stop()
    engine.stop()
    cv2.destroyAllWindows()
```

### HUD Overlay

```
┌─────────────────────────────────────────────────────────┐
│ Camera 07  [TRT]  persons: 3                            │  ← top bar, dark bg
│                                                         │
│  ┌──────┐     ┌──────┐                                 │
│  │#1    │     │#3    │   (bounding boxes + track IDs)  │
│  └──────┘     └──────┘                                 │
│  ─────────────── COUNT LINE ──────────────────────────  │  ← at y=45%
│                                                         │
│ IN: 12   OUT: 9   [R]=reset  [Q]=quit                  │  ← bottom bar, dark bg
└─────────────────────────────────────────────────────────┘
```

Boxes coloured green for persons above the line, orange for below (to indicate direction).

### RTSP Reader Inner Loop Detail

```python
# After connect + drain:
while self._running:
    if not cap.grab():
        break   # triggers reconnect

    ret, frame = cap.retrieve()
    if not ret or frame is None:
        continue

    if frame.shape[1] != FRAME_W:
        frame = cv2.resize(frame, (FRAME_W, FRAME_H), interpolation=cv2.INTER_LINEAR)

    with self._lock:
        self._frame = frame     # atomic reference swap
```

`cap.retrieve()` is called every grab iteration — this means every frame is decoded. The reader does not skip frames; it simply makes every decoded frame available. If inference runs slower than the stream, the inference engine always reads the most recent slot (not a queue of backlogged frames).

---

## Post-Design Constitution Check

No constitution constraints defined.

Self-review:
- ✅ Single responsibility per module (4 files, 4 clear jobs)
- ✅ No unnecessary abstraction (no Repository, no Service layer, no DI container)
- ✅ No premature generalisation (1 camera hardcoded, no plugin/config system)
- ✅ Minimum viable dependencies
- ✅ Clean shutdown path on both threads via `running = False`
- ✅ All spec requirements (FR-001 through FR-011) addressed in design
  - FR-005 "instantaneous person count" = `persons: N` shown in top HUD bar (clarified in spec.md after initial draft)
