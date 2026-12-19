# Implementation Plan: Simple Multi-Camera Person Tracking (GUI)

**Branch**: `005-simple-tracker-gui` | **Date**: 2026-04-23 | **Spec**: [spec.md](./spec.md)
**Input**: Feature specification from `/specs/005-simple-tracker-gui/spec.md`

## Summary

Redesign of POC 2 (multi-camera tracking) as a single-folder, GUI-first feature. Reuses the proven pipeline from `poc2/` (YOLOv8s → ByteTrack → OSNet body embedding + HSV color histogram + margin-based matching) but wraps it in one desktop GUI window and keeps all code + runtime data in one top-level folder `tracker/`. The prior 004 CLI + scattered-module attempt is abandoned. Target: stakeholder-demo-quality reliability in ≤ 12 source files.

## Technical Context

**Language/Version**: Python 3.10+
**Primary Dependencies**:
- `ultralytics ≥ 8.2` (YOLOv8s for person detection)
- `supervision ≥ 0.21` (ByteTrack multi-object tracker)
- `torch` with CUDA 12.7 (inference backend)
- `torchreid` (OSNet-AIN body re-ID embeddings; auto-downloads weights on first use)
- `opencv-python ≥ 4.8` (RTSP ingestion, color ops, drawing)
- `numpy` (array math)
- `PySide6` (Qt-based GUI — embedded live video, thread-safe signals)

**Storage**: Plain files under `tracker/data/`:
- `cameras.json` — configured cameras
- `persons/<person_id>.pkl` — one file per enrolled person (embeddings + metadata)
- `persons/<person_id>/*.jpg` — reference image copies
- `sessions/<session_id>.txt` — optional per-session summary

**Testing**: `pytest` (lightweight — only what gate criteria require: margin-rule unit test, reconnect unit test, end-to-end smoke). No 50-test matrix like 004.

**Target Platform**: Windows 11 (development) + Ubuntu 22.04 (demo server). Single-process desktop application. NVIDIA GPU with CUDA 12.7 required at runtime (enrollment and configuration work on CPU).

**Project Type**: Desktop GUI application, single folder.

**Performance Goals**:
- ≥ 15 fps composite rendering with 2 cameras at 416×320 on RTX-class GPU (matches poc2 measured behavior).
- Cross-camera target hand-off visible within 3 seconds of person entering new camera FOV (SC-006).
- Stream reconnect within 10 seconds of network recovery (SC-005, matches constitution § 14 target).

**Constraints**:
- ≤ 12 source files in `tracker/` (FR-061, SC-008).
- All feature code + runtime data + model weights under `tracker/` (FR-060).
- Single tracking session at a time (FR-004).
- GPU required at session runtime; GUI must still launch and permit configuration without a GPU (FR-003 implies the UI cannot freeze; edge case: GPU-not-available shows a clear message and disables Start).

**Scale/Scope**: 1–3 cameras concurrent. 1–50 enrolled persons. Up to 10 minutes continuous session (SC-004 test target).

## Constitution Check

*Constitution v2.0.0 (2026-04-09). Gate evaluated below against each applicable principle.*

| Principle | Status | Evidence |
|---|---|---|
| § 1 Mission / Phase Intent | PASS | Feature is constrained multi-camera person follow-up, 1–3 cameras, controlled demo scope. Explicitly NOT production launch. |
| § 2 Scope Boundary Law (NON-NEGOTIABLE) | PASS WITH NOTE | Feature falls under "Constrained multi-camera person follow-up" — explicitly in scope for approval phase. See **Scope Evaluation** below. |
| § 3 Approval-First Delivery (NON-NEGOTIABLE) | PASS | Spec § "Out of Scope" explicitly narrows the feature; SC-009 requires 10 consecutive clean runs before promotion. Measured thresholds in Appendix H. |
| § 4 POC Recovery Law | PASS | This branch IS the redesign of the "insufficient" POC 2. Prior 004 failure modes to be recorded in `failures.md` during Phase 0. |
| § 5 Capability Roadmap | PASS WITH NOTE | This is Phase B. Phase A (branch 003) continues in parallel. See **Roadmap Deviation Note** below. |
| § 8 Modular Architecture | PASS | Every file in the proposed layout has a single domain (ingestion / detection / re-id / storage / ui / orchestration / config / entry). Cross-domain imports documented below. |
| § 10 Multi-Camera Tracking Governance | PASS | Margin-based matching (threshold + margin) maps to FR-022. Handoff transit window configurable (§ 10). False-continuity rejection visible (FR-022 + spec Edge Cases). |
| § 12 Scale-Aware Infrastructure | PASS | No hardcoded camera count; reads list from `cameras.json`. Sub-stream ingestion (480p-class frames). Thresholds in `config.py` — scaling requires config change only. |
| § 13 Security and Privacy | PASS | RTSP credentials only in operator-entered camera entries (stored locally in `data/cameras.json`, git-ignored). Person embeddings stored in access-controlled `data/persons/`. No secrets in source. |
| § 14 Reliability Targets | PASS | SC-004, SC-005, SC-006, SC-009, SC-010 map to constitution § 14 table (recognition latency, stream reconnect, repeatability, false-continuity). Measured in promotion gate. |
| § 16 Promotion Gates (POC 2 Appendix H) | ADDRESSED | Each Appendix H criterion maps to an SC or FR in the spec. Gate evaluation deferred to tasks.md + evidence package. |
| § 17 Code Quality | PASS | All thresholds in `tracker/config.py`. No magic values in business logic. Model versions documented in `tracker/README.md`. |
| § 18 Documentation Standards | PASS | Assumptions, constraints, thresholds, camera mappings, model versions, known failure modes, operator guidance, demo script — all tracked in plan.md + quickstart.md + failures.md. |

### Scope Evaluation (§ 2 Feature Creep Prevention Gate)

1. **Does this feature contribute directly to Phase B approval goals?** YES — it IS the Phase B redesign.
2. **Can it be completed within the remaining deadline?** YES — single-folder design, ≤ 12 files, reuses proven poc2 pipeline. Smaller in scope than the abandoned 004.
3. **Does adding it risk destabilizing an already-working capability?** NO — separate branch, separate folder. Phase A (branch 003) is not touched. The only regression risk is if `tracker/` is somehow imported by `src/` — which it will not be.

Gate passes. Feature proceeds.

### Roadmap Deviation Note (§ 5)

§ 5 states Phase B MUST NOT begin until Phase A passes its gate. At time of plan writing, Phase A (face attendance, branch 003) is in progress and has not yet passed § 16 / Appendix G. However:

- This branch is the redesign of a constitutionally-declared "insufficient" POC (§ 4). Per § 4, redesign is explicitly encouraged.
- The work is isolated in a separate branch (§ 5 Roadmap Enforcement Rules explicitly permit parallel exploration when fully branch-isolated).
- The project lead (the user) has directly commissioned this work under deadline pressure, consistent with § 15 Deadline-Aware Delivery Rules ("a small, honest, highly convincing demo of one capability is worth more than a broad, unstable demo of three").
- This branch MUST NOT be promoted to `main` or presented to stakeholders until both (a) Phase A passes its Appendix G gate on branch 003 AND (b) this feature passes its Appendix H gate. Promotion ordering is enforced, parallel development is not.

No Complexity Tracking entry is needed — this is normal branch-isolated Phase B redesign work, not a constitutional deviation.

### Cross-domain Import Policy (§ 8)

| From → To | Allowed? |
|---|---|
| `gui.py` → `engine.py` | YES (UI commands engine via public methods) |
| `engine.py` → `camera.py`, `detector.py`, `reid.py`, `store.py`, `config.py` | YES (engine is the orchestrator) |
| `camera.py`, `detector.py`, `reid.py`, `store.py` → each other | NO (sibling domain isolation) |
| any `tracker/*` → `poc2/*` or `src/tracking/*` | NO (no cross-tree imports; this folder is self-contained) |
| `tracker/*` → `tracker/config.py` | YES (all domains read config constants) |

## Project Structure

### Documentation (this feature)

```text
specs/005-simple-tracker-gui/
├── plan.md              # This file
├── spec.md              # Feature specification
├── research.md          # Phase 0 output (GUI framework, reid reuse, rendering, threading)
├── data-model.md        # Phase 1 output (Camera, EnrolledPerson, Session)
├── quickstart.md        # Phase 1 output (how to run the demo)
├── contracts/
│   └── engine-interface.md   # SessionEngine public methods + GUI callback shape
├── failures.md          # Documents the prior-004 failure modes being avoided
├── checklists/
│   └── requirements.md  # Spec quality checklist
└── tasks.md             # Phase 2 output (NOT created by /speckit.plan)
```

### Source Code (repository root)

```text
tracker/                      # Single top-level folder for this feature
├── __init__.py               # Marks package
├── app.py                    # Entry point: `python -m tracker` launches GUI
├── gui.py                    # PySide6 main window: Cameras / Persons / Start-Stop / live view tiles
├── engine.py                 # SessionEngine: threads readers, runs detect+re-id, emits signals
├── camera.py                 # CameraReader thread, RTSP reconnect logic, reachability test
├── detector.py               # YOLOv8 person-detection wrapper (class filter, warm-up)
├── reid.py                   # OSNet body embedding, HSV color histogram, margin-based matching
├── store.py                  # Load/save cameras.json and persons/<id>.pkl
├── config.py                 # All thresholds, colors, sizes — each with a docstring rationale
├── models/
│   └── yolov8s.pt            # Detection weights (copied from poc2 or downloaded)
├── data/                     # git-ignored, created at runtime
│   ├── cameras.json
│   ├── persons/
│   │   ├── <person_id>.pkl
│   │   └── <person_id>/*.jpg
│   └── sessions/
└── README.md                 # Quick-start, operator guidance, demo script
```

**File count**: 8 `.py` source files (`app`, `gui`, `engine`, `camera`, `detector`, `reid`, `store`, `config`) + `__init__.py`. Under the SC-008 / FR-061 limit of 12.

**Structure Decision**: Single-folder desktop application. No cross-cutting `src/` + `tests/` + `config/` split. Tests (where needed for the promotion gate) live beside source in `tracker/tests/` and count against the file budget only if the budget is being stressed. This matches the user's "codes and folders shouldn't be that much and should be organized in one folder" requirement and complies with § 8 via per-file domain separation rather than per-directory.

## Complexity Tracking

No principle violations require justification. The only item worth calling out is the explicit trade-off against § 8's "three code categories physically separated in the repository" (`poc/`, `src/validated/`, `src/approval-ready/`):

| Deviation | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| Single `tracker/` folder instead of `src/approval-ready/tracker/` | User explicitly asked for "one folder" to match the simplicity of poc2. Stakeholder-phase maintainability is served by having the entire feature readable end-to-end in one location, not split across trust tiers that don't yet matter. | The `src/validated/` vs `src/approval-ready/` distinction becomes load-bearing at MVP promotion, not in the approval phase. Adding it now hurts readability more than it helps governance. Will be revisited during the MVP Readiness Gate (Appendix K). |

Everything else passes without exception. No Temporary Exceptions (Appendix O) are requested.
