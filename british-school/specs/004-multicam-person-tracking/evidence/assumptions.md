# Assumptions & Known Limitations

**Feature**: 004-multicam-person-tracking
**Purpose**: Honest disclosure of what this POC is and is NOT, so stakeholders approve the *right* thing.

This document is mandatory reading before approval. The system is credible precisely because it doesn't oversell what it can do.

---

## What This Feature IS

A controlled, operator-triggered re-identification tool for **one named enrolled person** across **1–3 pre-selected cameras** over a **bounded time window**.

- Real-Time Mode: live side-by-side video with bounding-box overlay and audio beep on confirmed match; PDF report at session end.
- Historical Search Mode: retrospective scan of recorded footage with progress indicator; same PDF at completion.

This is the feature. Anything outside this envelope is out-of-scope.

---

## What This Feature is NOT

- **Not campus-wide tracking.** 208 cameras cannot be used simultaneously with this POC. The hard limit is 3 cameras per query.
- **Not stranger identification.** The system cannot tell you who an unknown person is — it only confirms or rejects matches against enrolled profiles.
- **Not an alerting system.** There is no always-on background daemon, no push notifications, no SMS, no integration with access control. The operator starts every session explicitly.
- **Not continuous monitoring.** Sessions run until the operator stops them or the timeout fires. Nothing runs while the operator is away.
- **Not a prediction tool.** There is no forecasting of where a person will go next.
- **Not an integration point** for HR, attendance registers, or gate control — not in this phase.

---

## Controlled-Scenario Limitations

### Camera quality and placement

- **Analog cameras at distance produce weak face matches.** Face recognition works reliably only within ~4–6 meters frontal view. Beyond that, the system falls back to body re-ID (OSNet AIN), which is robust for clothing/shape but not for facial features.
- **Side-profile faces degrade face scoring.** The cascade handles this by down-weighting face and leaning on body embeddings, but the overall confidence label drops from HIGH to MEDIUM in those conditions.
- **Low-light / IR-only footage** has not been validated in this POC scope. Performance there is assumed degraded until the M3 threshold-tuning session proves otherwise.

### Volunteer / reference quality

- The feature performs best when the enrolled person's reference images match the deployment conditions: same clothing style, same rough time of day, same camera resolution range. The demo enrolls the same day.
- If the person changes clothes between enrollment and tracking, **body** similarity drops; if **face** similarity is strong enough (≥ `face_confirmation` = 0.55), face overrides body per the fusion rule.
- The reference profile needs at least 2 face or 2 body images for the margin rule to apply; with a single embedding the system cannot measure match-uniqueness and will return scores without the margin check.

### Single-enrolled-person scope per query

- Every session/query targets **exactly one** enrolled person. To search for a different person, the operator must stop the current session and start a new one.
- Two operators cannot run queries concurrently. The module-level `threading.Lock` rejects the second with `SessionBusyError` / `QueryBusyError`. By design.

### Maximum 3 cameras

- Hard-coded as a POC guardrail in `config/tracking_config.yaml → query.max_cameras`. Increasing this would require revisiting the real-time latency budget (currently ≤ 2s end-to-end on the demo workstation).

### No automatic actions

- The system never opens a door, triggers an alarm, updates an HR record, or notifies another system. The operator sees a sighting, verifies it visually, and decides what to do next.
- **Operator verification is mandatory before any action is taken on a HIGH-confidence sighting.** The system returns a probability; it does not return certainty.

---

## Real-Time Latency Target

- **Target**: ≤ 2 seconds end-to-end (capture → bounding box visible on screen).
- **Measurement**: `capture-to-sighting-event` delta in `RealtimeSession` (recorded in `SessionResult.latency_ms_median`).
- **Assumption**: Demo hardware (RTX 2080 Ti / RTX 6000 Ada) with `imgsz=320` YOLOv8s inference. Slower hardware will miss this target.
- **Frame-skipping under load** is acceptable provided the latency target is maintained.

---

## Historical Mode Time Budget

- **No hard SLA.** A 3-camera, 4-hour window completing within "a few minutes" is the reference benchmark — not a guarantee.
- **Operator responsibility**: Use the narrowest time window needed. Querying a full 24-hour window on 3 cameras is within contract but will take materially longer than a 1-hour window.
- **Hard timeout**: `historical.max_processing_seconds` in `tracking_config.yaml` (default 300). A query exceeding this returns exit code 5.

---

## Accuracy Disclosure

- **Target TP rate**: ≥ 80% HIGH-confidence detections in controlled demo conditions (one enrolled person walking a known 2-camera route).
- **Target FP rate**: ≤ 10% false HIGH-confidence matches.
- **These numbers apply to the controlled demo only.** Real-world deployment with varying lighting, distance, occlusion, and clothing change is expected to perform worse and MUST be re-measured on deployment hardware before production use.
- Per-sighting confidence scores are surfaced on the display and in the PDF — stakeholders should treat a HIGH label as "high confidence" not "proven identity."

---

## Data Handling

- **Everything under `data/`** (enrolled profiles, thumbnails, audit log, reports) **is git-ignored**. No biometric data is committed to the repository.
- **Audit log** is append-only JSONL. Lines are never modified once written. Retention is minimum 90 days per school incident-response policy.
- **Thumbnails** are retained 30 days per query then expire unless flagged.
- **Privacy**: The system only operates on enrolled persons with a documented authorization record. No anonymous population-wide matching.

---

## Dependencies and Environment

- **Python 3.10+** (tested on 3.14).
- **CUDA 12.7+** NVIDIA GPU required for real-time latency targets. CPU-only is technically functional but will miss the ≤ 2s target.
- **ONNX runtime GPU** for face (YuNet + ArcFace) in poc1 — assumed installed at M1 gate.
- **reportlab** for PDF generation.
- **OpenCV ≥ 4.8** with FFmpeg RTSP backend for DVR time-seek.

The venv is the authoritative environment. Do not rely on system-wide Python.

---

## Regulatory and Ethical Scope

- Use of this feature MUST comply with privacy and data-protection laws governing video surveillance in the school's jurisdiction.
- Enrolled persons MUST have given documented authorization.
- The audit log is the primary accountability mechanism — every session is traceable to an operator identity.
- **Operator and admin accounts must be real named individuals**, not shared logins.

---

## What Stakeholders Should Approve

After a successful demo per `demo_script.md`:

- ✅ The POC **architecture** (single-person, 1–3 cameras, controlled operator-triggered queries).
- ✅ The **accuracy envelope** observed in the 3 demo runs (specific TP% / FP% / latency numbers recorded in `test_results.md`).
- ✅ The **evidence trail** (audit log + PDF reports + thumbnails under `data/`).

After approval, scoping discussions for broader deployment (more cameras, more enrolled persons, always-on alerting) are separate projects that require their own spec, hardware sizing, and security review.
