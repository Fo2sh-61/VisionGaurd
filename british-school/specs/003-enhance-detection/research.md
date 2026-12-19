# Research: Enhance Detection, Latency & Cleanup
**Branch**: `003-enhance-detection` | **Date**: 2026-03-12

---

## §1 — Model Upgrade: Which YOLO Variant?

### Decision
**YOLOv8s** (Small) is the correct upgrade from YOLOv8n.

### Rationale

| Model    | Params  | mAP50-95 (COCO) | Estimated TRT FP16 @ 320 on RTX 2080 Ti | Risk |
|----------|---------|-----------------|------------------------------------------|------|
| YOLOv8n  | 3.2 M   | 37.3            | ~2–3 ms                                  | Current — too few detections |
| **YOLOv8s** | **11.2 M** | **44.9** | **~5–8 ms** | **Selected** |
| YOLOv8m  | 25.9 M  | 50.2            | ~12–18 ms                                | Viable but tight at 15 fps |
| YOLOv8l  | 43.7 M  | 52.9            | ~22–30 ms                                | Risky on CUDA fallback |

- RTX 2080 Ti: 11 GB VRAM, Turing sm_75, TRT 10.x. YOLOv8s uses ~1.2 GB VRAM at imgsz=320.
- DVR source is ~15 fps. Inference must complete in ≤67 ms per frame. YOLOv8s leaves 59–62 ms headroom under TRT.
- On CUDA fallback (no TRT): YOLOv8s estimates ~35–45 ms — still well under 67 ms budget.
- YOLOv8m is viable only if TRT is confirmed. On CUDA fallback at ~55–70 ms it starts cutting into the 67 ms budget; reject for safety.
- mAP improvement: YOLOv8s is +7.6 points over n. Sufficient to catch moderate-distance persons that n misses.

### Alternatives Considered
- **YOLOv8m**: Better accuracy (+12.9 pts) but marginal safety margin on CUDA fallback. Deferred to Tier 2.
- **YOLOv9s / YOLOv10s**: Not in ultralytics ≥8.2 default export path; adds integration risk. Reject.
- **YOLO11s**: Available in latest ultralytics. Slightly better accuracy than v8s but adds version uncertainty. Reject for stable POC.

---

## §2 — TRT Engine Invalidation on Model Swap

### Decision
Delete any cached `.engine` file for the old model when the model name changes in config.py.

### Rationale
TRT engines are model-specific and GPU-specific. An engine compiled for `yolov8n` will fail or produce garbage on `yolov8s`. The `_load_model()` function checks for `config.ENGINE_MODEL` by filename — if `ENGINE_MODEL = "yolov8s.engine"` is set and no such file exists, it will trigger a fresh TRT export automatically. No code change needed; only `poc/yolov8n.engine` (if it exists) should be deleted to avoid confusion.

### Alternatives Considered
- Auto-detect stale engine via hash/size check: adds complexity not justified for a POC.

---

## §3 — Latency Bottleneck Identification

### Decision
The current pipeline has no structural latency problem. The model is the dominant cost; upgrading to YOLOv8s with TRT FP16 is sufficient. No pipeline restructuring needed.

### Analysis
1. **Reader thread** (`reader.py`): `cap.grab()` tight loop with `cap.retrieve()`. Correct design. 8-frame buffer drain on connect eliminates DVR accumulation lag. No change needed.
2. **Inference thread** (`inference.py`): `time.sleep(0.05)` only on null-frame path (camera disconnected). On normal path: no sleep, immediate `model.predict()`. Correct.
3. **Display thread** (`app.py`): `cv2.waitKey(1)` — 1 ms minimum. Acceptable. Main bottleneck here is inference FPS; display keeps up as long as inference is faster than ~15 fps.
4. **Frame sharing**: Lock + reference swap, not a queue. No backlog accumulation risk. Correct.

### Conclusion
No pipeline code changes required. Model swap + TRT engine compilation fully addresses the performance requirement.

---

## §4 — File Cleanup Scope

### Decision
Remove exactly these files; change nothing else.

| File / Dir | Status | Action |
|------------|--------|--------|
| `poc/stream_processor.py` | Orphaned — batch-inference prototype from earlier exploration, not imported by any active file | **Delete** |
| `poc/templates/` | Contains `index.html` only — web UI stub not referenced by app.py | **Delete** |
| `poc/yolov8n.pt` | Replaced by yolov8s.pt | **Delete after yolov8s.pt confirmed present** |
| `poc/yolov8n.engine` (if present) | Engine for old model — invalid after swap | **Delete** |
| `e:/British School/yolov8n.pt` | Duplicate in project root — not used by app.py (app runs from poc/) | **Delete** |
| `e:/British School/yolov8m.pt` | Stray weight in root — not referenced anywhere in poc/ | **Delete** |
| `poc/RESULTS.md` | Active — update after test run | Keep |
| `poc/run.bat` | May be useful for operators to launch app | **Keep** (verify it references correct model) |

### Rationale
Every file marked for deletion is either: (a) not imported by any active `.py` file, or (b) a duplicate that creates confusion about which file the app uses. Removing them makes `poc/` contain exactly what runs.

### Verification Step (before deleting)
Run `grep -r "stream_processor\|templates\|yolov8n" poc/*.py` — confirm zero hits. Then delete.

---

## §5 — Engine File Naming Convention

### Decision
Engine filename matches model name: `yolov8s.pt` → `yolov8s.engine`. Both paths live in `poc/`.

### Rationale
The current `_load_model()` implementation already checks `os.path.join(_HERE, config.ENGINE_MODEL)`. Setting `ENGINE_MODEL = "yolov8s.engine"` in `config.py` is the only change needed — the function's logic handles the rest (if exists → load; else compile; else CUDA fallback).

---

## §6 — VRAM Budget Verification

| Component | Estimated VRAM |
|-----------|---------------|
| YOLOv8s model weights (FP16) | ~0.8 GB |
| Activation memory @ imgsz=320 | ~0.4 GB |
| ByteTrack state (negligible) | ~10 MB |
| cv2 / OS overhead | ~0.3 GB |
| **Total** | **~1.5 GB** |

RTX 2080 Ti has 11 GB. Headroom is large. No VRAM risk with YOLOv8s.
