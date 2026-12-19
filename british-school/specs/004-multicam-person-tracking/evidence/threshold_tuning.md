# Threshold Tuning Runbook — T041

**Feature**: 004-multicam-person-tracking
**Task**: T041 (Phase 7 / Polish)
**Status**: ⏳ RUNBOOK ONLY — Not yet executed. Real sweep requires live demo hardware (GPU workstation + 2 cameras + a volunteer walking the route).

---

## Purpose

Sweep the `thresholds.cross_camera_match` value in `config/tracking_config.yaml` across a reasonable range, measure true-positive and false-positive rates at each step, and select the value that achieves:

- **TP rate ≥ 80%** — the enrolled person is detected on both cameras for at least 80% of their actual passes.
- **FP rate ≤ 10%** — when a non-enrolled person is in frame, no more than 10% of detections land at HIGH confidence.

This is an M3 gate per `plan.md § Appendix H`.

---

## Prerequisites

1. Implementation complete through T040 (Phase 6). Confirm:
   ```bash
   cd "E:\British School"
   .venv\Scripts\python.exe -m pytest tests/ -v
   ```
   Expected: 43 passed + 8 skipped (fixture-gated).

2. `config/cameras.yaml` populated with two live cameras that cover a known walking route.

3. `config/users.yaml` populated with at least one admin + one operator.

4. **Enrolled volunteer** with a documented authorization record. Enrollment performed per `demo_script.md § 1`.

5. **Control person** (NOT enrolled) available for FP measurement.

---

## Sweep Design

| Step | `cross_camera_match` | Label cutoffs touched? |
|------|----------------------|------------------------|
| 1    | 0.40                 | `low_label` should drop to match this if chosen |
| 2    | 0.45                 | — |
| 3    | 0.50                 | — |
| 4    | 0.55                 | — |
| 5    | 0.60                 | conflicts with `medium_label=0.60` — see note |
| 6    | 0.65                 | — |

**Note**: `cross_camera_match` is the floor below which a sighting is `UNCERTAIN`. Keep it ≤ `medium_label` to avoid collapsing MEDIUM into UNCERTAIN.

For each step, change ONLY `thresholds.cross_camera_match` and `thresholds.low_label` (keep them equal by convention). Leave `high_label` and `medium_label` unchanged.

---

## Test Protocol Per Step

1. Edit `config/tracking_config.yaml`:
   ```yaml
   thresholds:
     cross_camera_match: <current_step>
     low_label:          <current_step>
   ```

2. **TP run** — volunteer walks the route 5 times:
   ```bash
   .venv\Scripts\python.exe src\cli\tracking_query.py realtime ^
     --person-id <volunteer_profile_id> ^
     --cameras   cam-a,cam-b ^
     --operator  op1 ^
     --timeout   5
   ```
   After each pass, volunteer steps out of frame for 10 seconds, then repeats. After the 5th pass, press Q.
   Open the PDF. Count:
   - **Actual passes**: 5 × 2 cameras = 10 expected sightings.
   - **HIGH/MEDIUM confirmed sightings**: from the movement timeline.
   - **UNCERTAIN**: from the grey-backed section.
   - **TP% for this step**: (HIGH + MEDIUM) / 10 × 100.

3. **FP run** — control person walks the same route 5 times with the volunteer's `--person-id` still active:
   - **HIGH confirmed sightings**: from the movement timeline (these are false positives).
   - **Expected total encounters**: 10.
   - **FP% for this step**: HIGH-labelled sightings / 10 × 100.

4. **Latency** — record `latency_ms_median` from the TP run stdout JSON summary.

5. Record results in the table below.

---

## Sweep Results

> ⏳ Not yet executed — fill in during the acceptance session.

| Step | `cross_camera_match` | TP% | FP% | Latency p50 (ms) | Notes |
|------|----------------------|-----|-----|------------------|-------|
| 1    | 0.40                 |     |     |                  |       |
| 2    | 0.45                 |     |     |                  |       |
| 3    | 0.50                 |     |     |                  |       |
| 4    | 0.55                 |     |     |                  |       |
| 5    | 0.60                 |     |     |                  |       |
| 6    | 0.65                 |     |     |                  |       |

---

## Selection

> ⏳ Complete after sweep.

**Selected threshold**: `cross_camera_match = <value>`
**Rationale**: `<why this step balances TP/FP best>`
**Updated config**: `config/tracking_config.yaml` committed with the selected value.

---

## Rollback Plan

If no step achieves both TP ≥ 80% AND FP ≤ 10%:

1. **Add a second reference body image** to the enrollment (the margin rule needs ≥ 2 embeddings).
2. **Re-check camera framing** — vertical / top-down angles degrade body re-ID; adjust camera placement so full body is visible.
3. **Re-run the sweep** with the improved setup before declaring the target unachievable.
4. If still below target: escalate per constitution § 14 — do NOT ship below the accuracy bar.

---

## Appendix H Gate Mapping

Per `plan.md § Appendix H Gate Mapping`:

- **Correct continuity rate ≥ 80% on test route** — measured in the TP run.
- **False continuity rate ≤ 10% on test route** — measured in the FP run.
- **Re-ID threshold + transit window externalized** — already passes (thresholds in YAML).

This runbook completes all three gates when executed and recorded above.
