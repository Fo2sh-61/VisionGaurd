# Data Model: Enhance Detection & Cleanup
**Branch**: `003-enhance-detection` | **Date**: 2026-03-12

---

## Detection Model Configuration

The detection model is fully governed by two constants in `config.py`. No other file needs to know which variant is active.

| Field | Type | Constraint | Value (003) |
|-------|------|------------|-------------|
| `PT_MODEL` | string | Filename of `.pt` weights in `poc/`. Must exist at startup. | `"yolov8s.pt"` |
| `ENGINE_MODEL` | string | Filename of compiled TRT engine in `poc/`. Generated on first run if TRT available. | `"yolov8s.engine"` |
| `CONFIDENCE` | float | 0.0–1.0. Person detections below this are discarded. | `0.40` (unchanged) |
| `INFER_IMGSZ` | int | Square inference resolution in pixels. Higher = more accurate, slower. | `320` (unchanged) |
| `INFERENCE_DEVICE` | int | GPU index. Must be integer 0, not string "cuda". | `0` (unchanged) |

### State Transitions (model loading)

```
Startup
  └─► poc/yolov8s.engine exists?
        YES ──────────────────────► load engine ──► runtime = "tensorrt"
        NO
          └─► TRT available? (trt.Builder instantiation test)
                YES ─────────────► export yolov8s.pt → yolov8s.engine
                                    export succeeded? ─► load engine ─► runtime = "tensorrt"
                                    export failed?    ─► [WARN]      ─► runtime = "cuda"
                NO ──────────────► [WARN]            ──► load .pt   ─► runtime = "cuda"
```

---

## Pipeline Frame Slot

The shared frame slot between reader and inference threads. Unchanged from 002.

| Field | Type | Constraint |
|-------|------|------------|
| `_frame` (FrameReader) | `np.ndarray \| None` | BGR, shape `(FRAME_H, FRAME_W, 3)`, dtype uint8 |
| `_display_frame` (InferenceEngine) | `np.ndarray \| None` | BGR annotated, same shape |

Both slots are guarded by `threading.Lock()` with reference swap. No copy on read.

---

## Active File Set (poc/)

After cleanup, `poc/` contains exactly these files:

| File | Purpose | Changed in 003? |
|------|---------|-----------------|
| `app.py` | Entry point, display loop, keypress | No |
| `config.py` | Constants only — PT_MODEL, ENGINE_MODEL updated | **Yes** |
| `inference.py` | AI engine, tracking, counting, annotation | No |
| `reader.py` | RTSP acquisition, reconnect | No |
| `requirements.txt` | Dependency list | No |
| `yolov8s.pt` | Model weights (downloaded) | **New** |
| `yolov8s.engine` | TRT engine (auto-generated at first run) | Auto |
| `RESULTS.md` | Test run notes | Update after test |
| `run.bat` | Operator launch shortcut | Verify correct |

**Removed in 003**:
- `stream_processor.py` — dead code
- `templates/` — dead directory
- `yolov8n.pt` — replaced
- `yolov8n.engine` — invalid for new model (if present)
- `../yolov8n.pt` (root) — duplicate
- `../yolov8m.pt` (root) — stray file
