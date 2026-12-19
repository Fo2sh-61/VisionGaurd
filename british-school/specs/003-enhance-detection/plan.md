# Implementation Plan: Enhance Detection, Reduce Latency & Cleanup

**Branch**: `003-enhance-detection` | **Date**: 2026-03-12 | **Spec**: [spec.md](spec.md)

## Summary

Upgrade the detection model from YOLOv8n to YOLOv8s (+7.6 mAP, 3.5× more parameters) for significantly better person detection. Remove all orphaned files from `poc/` (stream_processor.py, templates/, duplicate .pt files in root). No pipeline code changes are needed — the model swap is config-only; the TRT/CUDA fallback flow handles the rest automatically.

---

## Technical Context

**Language/Version**: Python 3.10+
**Primary Dependencies**: ultralytics ≥8.2, supervision ≥0.21, opencv-python ≥4.8, torch (CUDA 12.7)
**Storage**: Filesystem only — `.pt` weights, `.engine` TRT cache in `poc/`
**Testing**: Manual smoke tests (live stream verification) + console FPS log
**Target Platform**: Windows 11, NVIDIA RTX 2080 Ti (11 GB VRAM, sm_75, CUDA 12.7)
**Project Type**: Desktop AI pipeline (single camera, single feature)
**Performance Goals**: ≥10 fps display, ≤2 s end-to-end latency, ≤13% frame drop rate
**Constraints**: Must stay within Tier 1 (single-camera, single-feature). No pipeline restructuring.
**Scale/Scope**: 1 camera, 1 feature (people counting), local display window

---

## Constitution Check

*Pre-design gate — verified against constitution v1.0.1*

| Principle | Status | Notes |
|-----------|--------|-------|
| I. Latency First | PASS | Reader thread unchanged. grab() loop unaffected by model swap. |
| II. Incremental AI | PASS | Tier 1 only. Single-camera, single-feature. Model accuracy improvement within same tier. |
| III. GPU-First | PASS | TRT FP16 remains primary. CUDA fallback preserved. Engine filename updated in config only. |
| IV. Single Responsibility | PASS | Only config.py changes. Module boundaries unchanged. |
| V. Observability | PASS | FPS log every 5 s unchanged. HUD unchanged. Reconnect placeholder unchanged. |

**Gate result: ALL PASS. Proceed to implementation.**

*Post-design re-check*: No structural changes to pipeline → principles unchanged. All still PASS.

---

## Project Structure

### Documentation (this feature)

```text
specs/003-enhance-detection/
├── plan.md          ← this file
├── research.md      ← Phase 0 complete
├── data-model.md    ← Phase 1 complete
├── quickstart.md    ← Phase 1 complete
├── checklists/
│   └── requirements.md
└── tasks.md         ← Phase 2 (/speckit.tasks)
```

### Source Code (poc/)

```text
poc/
├── app.py           # unchanged
├── config.py        # PT_MODEL + ENGINE_MODEL updated
├── inference.py     # unchanged
├── reader.py        # unchanged
├── requirements.txt # unchanged
├── yolov8s.pt       # new (downloaded)
├── yolov8s.engine   # auto-generated on first TRT run
├── run.bat          # verify path references
└── RESULTS.md       # update after 30-min stability run
```

**Deleted in this branch**:
- `poc/stream_processor.py`
- `poc/templates/`
- `poc/yolov8n.pt`
- `poc/yolov8n.engine` (if present)
- `yolov8n.pt` (project root)
- `yolov8m.pt` (project root)

**Structure Decision**: Single project, unchanged module layout. Only config.py touched for model swap; filesystem cleanup is purely deletions.

---

## Design Decisions

### DD-001: YOLOv8s over YOLOv8m
- **Decision**: YOLOv8s (11.2 M params, mAP 44.9)
- **Rationale**: On CUDA fallback without TRT, YOLOv8m at imgsz=320 approaches the 67 ms per-frame budget (~55–70 ms estimated). YOLOv8s at ~35–45 ms leaves comfortable margin. Both deliver large accuracy improvement over n; s is the safer choice for a stable POC.
- **Future**: YOLOv8m can be enabled for Tier 2 when TRT is confirmed available.
- **Config toggle**: Change `PT_MODEL`/`ENGINE_MODEL` in config.py to swap back to n or up to m at any time.

### DD-002: Config-only model swap
- **Decision**: Only `config.py` changes. Zero changes to inference.py, reader.py, app.py.
- **Rationale**: The existing `_load_model()` function is already parameterised by `PT_MODEL`/`ENGINE_MODEL`. Adding the new model variant requires no code modification.

### DD-003: Pre-verify before delete
- **Decision**: Run `grep -r "stream_processor\|templates\|yolov8n" poc/*.py` before deleting any file.
- **Rationale**: Confirm zero references to files being deleted before removal. Safety gate documented in tasks.md.

---

## Complexity Tracking

> No constitution violations. Table empty.
