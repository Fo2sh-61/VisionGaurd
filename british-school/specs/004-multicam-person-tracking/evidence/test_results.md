# Acceptance Test Results — T042

**Feature**: 004-multicam-person-tracking
**Task**: T042 (Phase 7 / Polish)
**Status**: ⏳ RUNBOOK ONLY — Not yet executed. Real runs require live demo hardware and must be performed after T041 threshold tuning.

---

## Purpose

Run the full demo script (spec § 17) three consecutive times — Real-Time Mode first, Historical Mode second — and prove all three runs pass the acceptance criteria:

- **TP ≥ 80%**
- **FP ≤ 10%**
- **Real-time latency ≤ 2s (median)**

This is the final M3 gate before stakeholder approval.

---

## Prerequisites

1. T041 threshold tuning complete with a selected `cross_camera_match` value committed to `config/tracking_config.yaml`.
2. Demo hardware verified (same workstation as production, same cameras).
3. Volunteer enrolled with 2 face + 2 body reference images.
4. Recording software (OBS / ffmpeg / VLC) ready to capture each camera feed for the Historical comparison.

---

## Protocol per Run

### Real-Time Mode

1. Start the Real-Time session per `demo_script.md § 2.1`.
2. Volunteer walks the route — 5 passes across both cameras.
3. Control person walks the route — 5 passes (to measure FP).
4. Press Q. Record stdout summary.
5. Open `data/reports/<session_id>.pdf` — count confirmed sightings.

### Historical Mode

1. Using the clip captured during the Real-Time session, run `historical_query` per `demo_script.md § 3.3`.
2. Record stdout summary.
3. Open `data/reports/<query_id>.pdf` — compare with Real-Time PDF.

### Acceptance Calculation

Per run, for the enrolled volunteer:
- **Actual passes**: 5 × 2 cameras = 10 expected confirmed sightings.
- **TP%**: (HIGH + MEDIUM confirmed sightings for volunteer) / 10 × 100.
- **FP%**: HIGH confirmed sightings for control person (10 encounters) / 10 × 100.
- **Latency p50**: `latency_ms_median` from the Real-Time stdout JSON.

A run **PASSES** if TP% ≥ 80 AND FP% ≤ 10 AND latency_p50 ≤ 2000.

---

## Results Table

> ⏳ Fill in during the acceptance session.

| Run | Real-Time TP% | Real-Time FP% | Latency p50 (ms) | Historical TP% | Historical FP% | Pass/Fail | Notes |
|-----|---------------|---------------|-------------------|-----------------|-----------------|-----------|-------|
| 1   |               |               |                   |                 |                 |           |       |
| 2   |               |               |                   |                 |                 |           |       |
| 3   |               |               |                   |                 |                 |           |       |

**Acceptance**: All 3 rows must show "Pass" for M3 approval.

---

## Per-Run Evidence Pointers

Per run, record:

- Real-Time `session_id`: → `data/reports/<session_id>.pdf`
- Historical `query_id`: → `data/reports/<query_id>.pdf`
- Audit entries: last 2 lines of `data/audit/audit.jsonl` (1 realtime + 1 historical)
- Thumbnails: `data/sightings/<session_id>/` and `data/sightings/<query_id>/`

| Run | Real-Time session_id | Historical query_id |
|-----|----------------------|---------------------|
| 1   |                      |                     |
| 2   |                      |                     |
| 3   |                      |                     |

---

## Demo Conditions

> ⏳ Fill in during the acceptance session.

- **Date of runs**:
- **Hardware**: (CPU, GPU, RAM)
- **Cameras used**: (type, resolution, placement)
- **Enrolled person**: (name, role, staff ID)
- **Control person**: (for FP measurement — name or "staff volunteer A")
- **Lighting**: (indoor daylight / tungsten / mixed)
- **Time of day**:
- **Selected threshold** (from T041): `cross_camera_match = <value>`

---

## Cross-Camera Consistency Check

The PDF from each mode should list the same set of confirmed cameras for the volunteer's passes. For each run, confirm:

| Run | Real-Time confirmed cameras | Historical confirmed cameras | Consistent? |
|-----|-----------------------------|-------------------------------|--------------|
| 1   |                             |                               |              |
| 2   |                             |                               |              |
| 3   |                             |                               |              |

If inconsistent, investigate the timestamp of the first missed detection — either clip capture dropped a frame (Historical issue) or the Real-Time session skipped under load (see latency).

---

## Failure Handling

- **1 run fails TP/FP/latency**: Diagnose the single failure — lighting shift? Camera glitch? Re-run that one only.
- **2+ runs fail**: Do NOT ship. Return to threshold tuning (T041) with additional reference images or camera-placement adjustment.
- **All 3 pass**: Feature is APPROVAL-READY. Proceed to T045 (update `checkpoints.md`).

---

## Appendix H Gate Mapping

| Gate | This document | Evidence |
|------|---------------|----------|
| Camera pair + spatial relationship documented | Demo Conditions section | `config/cameras.yaml` |
| Correct continuity rate ≥ 80% on test route | Results Table → TP% | PDFs under `data/reports/` |
| False continuity rate ≤ 10% on test route | Results Table → FP% | PDFs |
| Handoff confidence scores visible in demo | Yes (overlay in Real-Time Mode) | Observed live |
| At least one rejected false-link shown | Control person row — all UNCERTAIN | Uncertain section in PDF |
| Re-ID threshold + transit window externalized | Selected threshold in Demo Conditions | `config/tracking_config.yaml` |
| Real-time latency ≤ 2s | Latency p50 column | stdout `latency_ms_median` |
| Phase A still functional (no regression) | poc1 attendance check | separate quick smoke test |
| Demo run 3 consecutive times without failure | Results Table rows 1-3 | This file |
| Assumptions and limitations documented | `evidence/assumptions.md` | T044 output |

All gates green → M3 APPROVAL-READY.
