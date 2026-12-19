# Feature Specification: Constrained Multi-Camera Person Tracking

**Feature Branch**: `004-multicam-person-tracking`  
**Created**: 2026-04-16  
**Status**: Draft  

---

## 1. Feature Summary

**Constrained Multi-Camera Person Tracking** is a controlled re-identification feature that operates in two modes: **Real-Time Mode** (live streaming from 1–3 selected cameras with immediate match detection) and **Historical Search Mode** (retrospective search over a time window of recorded footage). The operator selects the mode, the enrolled person, and the camera sources — which may be a local webcam, an IP camera, or a DVR-connected camera channel.

The core value is demonstrated when 2 or more cameras are used — cross-camera sighting of the same person is the primary goal. The system returns sightings with confidence scores and evidence thumbnails; uncertain matches are explicitly flagged. No match is silently assumed.

This feature is scoped as a proof-of-concept (POC) to demonstrate stakeholder value. It is not full campus-wide tracking. Its primary goals are low latency in real-time mode, high accuracy across both modes, and credibility within a small, controlled scenario.

---

## 2. Problem Statement

When a security incident occurs — or when attendance patterns need to be verified — school staff currently have no automated way to follow a specific known person's movement across cameras. Manual scrubbing through DVR footage from multiple cameras is slow, error-prone, and requires significant staff time.

This feature provides a targeted, operator-driven tool: given a known person, show where they were seen across a small defined set of cameras during a specified time window. The result must be trustworthy — honest about what was found and what was uncertain — so that staff and school leadership can act on it with confidence.

---

## 3. Business Value

- **Reduces investigation time**: Replaces 30–90 minutes of manual DVR review with a structured, time-ordered sighting report generated in seconds.
- **Demonstrates AI credibility**: Showing honest confidence scores (not just "found" / "not found") builds stakeholder trust in the AI system's outputs.
- **Enables stakeholder approval**: A working controlled demo on 2–3 cameras provides a tangible, low-risk proof of concept that justifies broader deployment.
- **Supports incident response**: Assists security or administration staff in constructing a movement timeline for a specific person after an incident.
- **Scales naturally**: The controlled 2–3 camera design can grow to 5, 10, and eventually campus-wide as trust and infrastructure expand.

---

## 4. In-Scope Behavior

### Both Modes (shared behavior)
- Operator selects a known enrolled person from a reference database.
- Operator selects 1–3 camera sources. Selecting 2 or more cameras is the intended use case for cross-camera tracking; a single-camera query is valid but limited in demo value.
- Camera sources may be: a local webcam (by device index), an IP camera (by RTSP URL), or a DVR channel (by RTSP URL + channel). The operator configures these at setup time; no conflicts or missing-data errors at runtime.
- Sightings include: camera name, timestamp, confidence score, confidence label (HIGH / MEDIUM / LOW / UNCERTAIN), and evidence thumbnail.
- Below-threshold sightings are shown in a dedicated UNCERTAIN section — never mixed with confirmed matches.
- Results are presented in chronological order.

### Real-Time Mode (live streaming)
- Operator starts a live tracking session targeting the selected cameras and enrolled person.
- System processes each camera's live stream continuously, detecting and matching the enrolled person frame by frame with minimized latency.
- Each confirmed sighting appears on screen immediately as it is detected — no waiting for session end.
- Session runs until the operator manually stops it or a configurable session timeout is reached.
- At session end, a Movement Tracking Report is generated covering the full session.

### Historical Search Mode (recorded footage)
- Operator specifies a time window (start datetime, end datetime).
- System searches the recorded footage from the selected cameras within the time window.
- A Movement Tracking Report is generated at query completion.

---

## 5. Out-of-Scope Behavior

- Full campus-wide tracking across all 208 cameras.
- Tracking of unknown or unenrolled persons.
- Automatic alert generation triggered by this feature.
- Identifying who a person is from appearance alone (no face recognition of strangers).
- Predicting where a person will go next.
- Searching across more than 3 cameras in a single query (POC limit).
- Integration with external systems (HR, access control, attendance registers) in this phase.
- Any form of continuous background monitoring triggered by this feature.

---

## 6. Primary User / Operator Workflow

**Actors**:
- **Operator** (security officer or authorized staff): runs queries, views sighting results, exports reports.
- **Admin** (system administrator): configures the confidence threshold, views the audit log, manages enrolled person profiles.

**Real-Time Mode Workflow**:

1. Operator opens the tracking tool.
2. Operator selects **Real-Time Mode**.
3. Operator selects the enrolled person (name + thumbnail shown for confirmation).
4. Operator selects 1–3 camera sources (from pre-configured list or manually entered with display name). System validates reachability — any unreachable source is flagged before the session starts.
5. Operator starts the session.
6. System opens the live video feed(s) and begins processing frames in real time:
   - Live video window shows the camera feed with a bounding box and confidence label drawn around the enrolled person whenever detected.
   - A live sighting log panel beside the video updates immediately each time a confirmed or uncertain sighting is recorded: camera name, timestamp, confidence score, confidence label.
7. Session runs until the operator clicks Stop or the configurable session timeout is reached.
8. At session end, the system generates a Movement Tracking Report (PDF) covering all sightings from the session.

**Historical Search Mode Workflow**:

1. Operator opens the tracking tool.
2. Operator selects **Historical Search Mode**.
3. Operator selects the enrolled person.
4. Operator selects 1–3 camera sources.
5. Operator sets the time window (start datetime, end datetime).
6. Operator submits the query.
7. System processes footage with a progress indicator shown throughout.
8. System returns a Movement Tracking Report at completion — sightings in chronological order, UNCERTAIN section at the bottom.

---

## 7. Inputs

| Input | Description | Required |
|-------|-------------|----------|
| Operating mode | Real-Time Mode (live streaming) or Historical Search Mode (recorded footage) | Yes |
| Enrolled person profile | Name, face image(s), full-body reference image(s) stored in reference DB | Yes |
| Camera selection | 1–3 cameras. Operator picks from the pre-configured list **or** enters a source directly: webcam device index (e.g., `0`), IP camera RTSP URL, or DVR channel RTSP URL | Yes |
| Camera display name | Human-readable label for any manually-entered camera (e.g., "Laptop Webcam", "Corridor IP Cam") | Yes for runtime-entered cameras |
| Time window | Start datetime and end datetime — **Historical Mode only** | Historical mode only |
| Session timeout | Maximum duration for a Real-Time session before auto-stop (default: configurable, suggested 30 min) | Real-time mode only |
| Confidence threshold | Minimum score to include a sighting (default: configurable per deployment, suggested 0.5) | No (default used) |

---

## 8. Outputs

The primary output of a completed query is a **Movement Tracking Report** — a self-contained professional document that can be handed to school leadership, security staff, or kept on file for an investigation. It is not a raw data dump; it must be readable and actionable without system access.

| Output | Description |
|--------|-------------|
| **Real-time video display** | Live camera feed(s) with bounding box and confidence label overlaid on the detected person — shown during Real-Time Mode sessions only |
| **Live sighting log** | Panel beside the video that updates in real time: camera name, timestamp, confidence score, label — each entry appears the moment a sighting is detected |
| **Movement Tracking Report** | Structured professional report generated automatically at session/query end — covers both modes |
| — Person Identity Section | Enrolled person's name, profile photo, role/department, and student/staff ID. This section is a compact header — the tracking information is the primary content of the report. |
| — Movement Timeline | Chronological route: Camera → Timestamp → Thumbnail → Confidence, one entry per sighting |
| — Route Summary | Plain-language summary: "Person was first seen at [Camera A] at [time], then at [Camera B] at [time], last seen at [Camera C] at [time]" |
| — Per-sighting: confidence score | Numeric score (0.0–1.0) |
| — Per-sighting: confidence label | HIGH (≥0.80) / MEDIUM (0.60–0.79) / LOW (0.50–0.59) / UNCERTAIN (<0.50) — uncertain sightings explicitly marked |
| — Per-sighting: evidence thumbnail | Cropped frame showing the detected person with timestamp overlay |
| — Query Metadata | Operator name, query date/time, cameras searched, time window covered |
| — No-match statement | If no sightings found, the report explicitly states this rather than being empty |
| Export format | Report is generated as a downloadable PDF, suitable for printing and filing |

---

## 9. Functional Requirements

- **FR-001**: The system MUST allow an operator to select exactly one enrolled person per query.
- **FR-002**: The system MUST allow the operator to select between 1 and 3 camera sources per query. Sources may be selected from the pre-configured camera list **or** entered manually at runtime as: a local webcam device index (integer), an IP camera RTSP URL, or a DVR channel RTSP URL. Manually-entered cameras MUST require a display name. The system MUST validate each source before the query begins and report any unreachable source clearly — no silent failures at runtime.
- **FR-003**: The system MUST allow the operator to define a time window with explicit start and end datetime values.
- **FR-004**: The system MUST search only the footage from the selected cameras within the defined time window — no other cameras or time ranges.
- **FR-005**: The system MUST return candidate sightings in chronological order (earliest first).
- **FR-006**: Each sighting MUST include: camera name, timestamp, numeric confidence score, confidence label, and evidence thumbnail.
- **FR-007**: The system MUST include all sightings in the report, including those below the confidence threshold. Sightings below threshold MUST be explicitly labelled UNCERTAIN, visually distinguished (e.g., greyed out or marked separately), and grouped in a dedicated "Uncertain Sightings" section at the bottom of the report — never mixed into the confirmed sightings list.
- **FR-008**: The system MUST NOT silently merge separate detections from the same camera into a single sighting unless they form a single continuous unbroken detection.
- **FR-009**: The evidence thumbnail MUST show the detected person cropped from the source frame, with enough surrounding context to be visually verifiable.
- **FR-010**: The system MUST display the total number of sightings found, the cameras searched, and the time window in a summary section of the results.
- **FR-011**: The system MUST handle the case where no sightings are found and display a clear "no matches found" message rather than an empty or ambiguous result.
- **FR-012**: The system MUST automatically generate a Movement Tracking Report upon query completion. The report structure MUST be:
  1. **Identity header** (compact): person's name, profile photo, role/department, student/staff ID.
  2. **Movement tracking section** (primary content): chronological route across cameras — each sighting shows camera name, timestamp, evidence thumbnail, confidence score, and confidence label. This is the most important part of the report.
  3. **Route summary**: plain-language narrative of the person's path (e.g., "First seen at Main Entrance at 08:14, then Corridor B at 08:17, last seen at Admin Wing Door at 08:21").
  4. **Uncertain Sightings section**: all below-threshold sightings, visually separated.
  5. **Query metadata footer**: operator name, query submission time, cameras searched, time window.
  The report MUST be exportable as a PDF.
- **FR-016**: In Real-Time Mode, the system MUST display all selected camera feeds simultaneously in a single window — arranged side by side (grid/row layout). Each feed shows the live video with a bounding box and confidence label drawn directly on the enrolled person whenever they are detected in that camera's frame. All cameras remain visible at the same time so the operator can observe cross-camera movement.
- **FR-017**: In Real-Time Mode, the system MUST show a live sighting log beside the video that appends a new entry immediately upon each detection: camera name, timestamp, confidence score, and confidence label. Each new confirmed sighting entry MUST briefly highlight visually (e.g., flash or colour accent) and the system MUST emit a short audio beep to draw the operator's attention. UNCERTAIN sightings appear in the log without the audio alert.
- **FR-018**: In Real-Time Mode, the session MUST continue until the operator explicitly stops it or the configurable session timeout is reached. The system MUST NOT stop automatically on a detected sighting.
- **FR-015**: The system MUST process only one query at a time. If a second query is submitted while one is in progress, the system MUST reject it immediately with a clear message: "A query is currently running — please wait for it to complete before submitting a new one."
- **FR-013**: The confidence threshold MUST be configurable by an **Admin** role user only — it must not be hardcoded and must not be editable by Operator role users.
- **FR-014**: The system MUST use the enrolled person's reference data (face image and/or body image) as the sole basis for matching — no guesswork from partial identifiers.

---

## 10. Non-Functional Requirements

- **NFR-001 — Real-Time Detection Latency**: In Real-Time Mode, the end-to-end detection latency — from the person appearing in the camera frame to the bounding box appearing on screen and the sighting entry appearing in the log — MUST be ≤ 2 seconds on the target demo hardware (current GPU workstation). This is the primary latency target for the POC. Frame-skipping under load is acceptable provided the latency target is maintained.
- **NFR-001b — Historical Processing Time**: In Historical Search Mode, query processing time scales with the selected time window and hardware. A progress indicator MUST be shown throughout. Operators should use the narrowest window needed to minimize wait time. No hard SLA; the reference benchmark is a 3-camera, 4-hour window completing within a few minutes on the current GPU.
- **NFR-002 — Accuracy**: In a controlled demo scenario with a clear reference profile, the system MUST achieve a true positive rate ≥ 80% for HIGH-confidence sightings.
- **NFR-003 — False certainty**: The false positive rate for HIGH-confidence sightings MUST be ≤ 10% in controlled conditions.
- **NFR-004 — Auditability**: Every query MUST be logged with: operator identity, person queried, cameras selected, time window, timestamp of query, and number of results returned.
- **NFR-005 — Access control**: Only users with the **Operator** role MUST be able to initiate queries. Only users with the **Admin** role MUST be able to configure the confidence threshold, manage enrolled profiles, and access the audit log. Unauthorized users MUST be blocked from all actions.
- **NFR-006 — Data integrity**: Evidence thumbnails and query logs MUST be stored with write-once semantics — they MUST NOT be modifiable after creation.
- **NFR-007 — Privacy**: The system MUST only operate on enrolled persons with a documented authorization record. No anonymous population-wide matching.

---

## 11. Assumptions

- The enrolled person database already exists or will be created as part of a separate enrollment step (out of scope for this feature).
- Camera sources may be a local webcam (device index), an IP camera (RTSP URL), or a DVR channel (RTSP URL + channel). All three types MUST work without conflict.
- In Real-Time Mode, the system processes live streams directly. In Historical Search Mode, the system accesses recorded footage segments from the DVR or a local file path.
- A small set (2–3) of cameras have been pre-mapped to known physical routes for the POC scenario.
- The reference profile contains at minimum one clear face image or one clear full-body image per enrolled person.
- The confidence threshold default of 0.5 is a starting point; administrators are expected to tune it during acceptance testing.
- The operator is a trained staff member, not a general user — minimal hand-holding in the UI is acceptable for the POC.
- Export functionality means a static downloadable file; no live streaming of reports to external systems.

---

## 12. Constraints

- **Camera limit**: Maximum 3 cameras per query (POC constraint — not a permanent limitation).
- **Person scope**: Only enrolled, known persons can be queried. Unknown person tracking is out of scope.
- **Camera access**: The system can access any camera source the operator can reach — local webcam, IP camera on the network, or DVR channel. Unreachable sources are reported as errors before the query begins.
- **Hardware**: POC runs on the current AI workstation GPU. Higher camera counts at full frame rate will require a more powerful GPU (planned for post-approval phase with multi-DVR deployment).
- **Regulatory**: Any use of this feature must comply with applicable privacy and data protection laws governing video surveillance in the school's jurisdiction.

---

## 13. Acceptance Criteria

- **AC-001**: Given a clear reference profile and 3 selected cameras over a 4-hour window, the system returns a completed Movement Tracking Report with progress shown throughout processing.
- **AC-002**: All returned HIGH-confidence sightings have a confidence score ≥ 0.80 and are visually verifiable from the thumbnail.
- **AC-003**: All sightings below the confidence threshold appear in a dedicated "Uncertain Sightings" section at the bottom of the report, visually distinguished from confirmed sightings. None are mixed into the confirmed sightings list.
- **AC-004**: The results list is in strict chronological order with no duplicate sightings (unless multiple distinct detections occurred).
- **AC-005**: When no match is found, the system displays a clear "no matches found" message.
- **AC-006**: Every query is recorded in the audit log with all required fields (operator, person, cameras, time window, result count).
- **AC-007**: An unauthorized user attempting to run a query is blocked and an access denial event is logged.
- **AC-008**: The export function produces a file containing all sightings, thumbnails, confidence scores, and query metadata.
- **AC-009**: In a controlled demo scenario (known person walking through 3 selected cameras), at least 80% of actual passes are captured as HIGH or MEDIUM confidence sightings.
- **AC-010**: In the same controlled demo, no more than 1 false HIGH-confidence match is returned for a person who did NOT appear in the footage.
- **AC-011**: In Real-Time Mode, bounding box overlay and live log entry appear within ≤ 2 seconds of the enrolled person entering the camera frame on the demo hardware.

---

## 14. Failure Cases

| Failure | Expected System Behavior |
|---------|--------------------------|
| No footage available for selected camera/time window | Return "no footage available for [camera] in [time window]" — do not return empty sightings list without explanation |
| Reference profile is low quality (blurry, low resolution) | Warn operator: "Reference image quality is low — results may be unreliable" before processing |
| All sightings fall below confidence threshold | Return "no sightings above confidence threshold found" — do not return an empty list without explanation |
| Camera stream unavailable / footage corrupted | Skip affected camera, report it as "footage unavailable" in the summary, continue with remaining cameras |
| Query takes longer than 120 seconds | Surface a timeout error and allow the operator to retry with a narrower time window |
| Enrolled person profile not found | Return clear error: "Person profile not found" — do not proceed with an empty reference |

---

## 15. Edge Cases

- A person appears and then re-appears on the same camera within the time window (e.g., doubled back) — system must list these as separate sightings, not one.
- Multiple enrolled persons share very similar appearance — system must return the best-match score only for the queried person; it must not blend matches with others.
- The time window spans midnight (e.g., 23:00–01:00 next day) — system must handle cross-day queries correctly.
- Operator selects only 1 camera — system must still function and return results for that camera.
- The person appears only partially in frame (e.g., entering at the edge of the camera view) — system may detect them; confidence score must reflect the partial-view uncertainty.
- Footage from one camera is available but another is not for the same time window — system reports partial results and clearly labels which camera's footage was missing.
- A new reference profile was enrolled after the footage was recorded — system must be able to match against historical footage retroactively.
- Operator submits the same query twice — system should return consistent results (deterministic matching), not different sightings on repeated runs.

---

## 16. Logging / Observability Needs

**Audit Log** (mandatory, write-once):
- Query ID (unique per query)
- Operator identity
- Person queried (name + profile ID)
- Cameras selected
- Time window (start, end)
- Query submission timestamp
- Query completion timestamp
- Number of sightings returned (total, per-confidence-band)
- Whether export was triggered

**System / Operational Log**:
- Processing time per camera segment
- Confidence score distribution per query (for threshold tuning)
- Any footage unavailability events
- Timeout or error events with camera and time range details
- Access denial events (unauthorized query attempts)

**Retention**:
- Audit logs: retain for minimum 90 days (aligned with school's incident response policy).
- Thumbnails and sighting evidence: retain for minimum 30 days per query, then auto-expire unless flagged for an active investigation.

---

## 17. Demo Scenario for Stakeholder Approval

**Setup**:
- 1 enrolled person (known staff member or consenting volunteer) with a clear face and body reference photo.
- 2–3 camera sources selected (laptop webcam + IP camera, or DVR channel — whichever is available at demo time). Cameras cover a natural short walking route.

**Demo Steps — Real-Time Mode (primary demo)**:
1. Operator opens the tool and selects Real-Time Mode.
2. Operator selects the enrolled person.
3. Operator selects 2–3 camera sources (from list or enters RTSP URL / webcam index directly).
4. Operator starts the session.
5. Enrolled person walks in front of Camera 1 — bounding box and confidence label appear on screen within ≤ 2 seconds.
6. Live sighting log shows the entry instantly: camera, timestamp, HIGH/MEDIUM confidence.
7. Person moves to Camera 2 — same detection and log update happen.
8. Operator stops the session. PDF report is generated automatically.
9. Operator opens and reviews the report — movement timeline, thumbnails, route summary visible.

**Demo Steps — Historical Mode (secondary demo)**:
1. Operator switches to Historical Search Mode.
2. Selects the same enrolled person and cameras.
3. Sets time window covering the Real-Time session just completed (or a pre-recorded clip).
4. Submits query — progress indicator shown throughout.
5. Report generated with same sightings — confirms both modes produce consistent results.

**What stakeholders see**:
- The system found the person, in order, across cameras.
- Confidence scores were shown honestly — not just "found / not found".
- Processing was fast.
- Results were exportable and auditable.
- The system did not claim to find the person where they were not present.

**Anti-demo (important for credibility)**:
- Run the same query for a different enrolled person who did NOT appear in the footage.
- System must return "no sightings above confidence threshold found".
- This demonstrates that the system says no when the answer is no — building trust.

---

## 18. Risks and Limitations

| Risk | Severity | Mitigation |
|------|----------|------------|
| Analog camera image quality is low at distance | High | Demo uses cameras closest to the person; flag limitation honestly in stakeholder presentation |
| Face matching degrades in side-profile or obscured views | High | Body re-identification (appearance features) used as fallback; confidence scores reflect this |
| A person wearing similar clothing to the enrolled reference may produce false HIGH matches | Medium | Confidence threshold tuning and operator verification of thumbnails mitigates this |
| Enrolled profile with only one reference image may miss appearance variation | Medium | Recommend 2–3 reference images (front, side, different clothing) during enrollment |
| POC processing time may exceed 60s for longer time windows on slower hardware | Medium | POC scoped to ≤4-hour windows; timeout with clear message if exceeded |
| Privacy or consent concerns from school stakeholders | Medium | Demo uses consenting volunteer only; document explicit authorization for any real-person query |
| Operator error (wrong camera selection or time window) | Low | UI shows selected cameras and time window clearly on review screen before submission |

**Known Limitation to Communicate Honestly**:
The analog CCTV cameras in this school were not installed for AI analysis. Image quality — especially at distance, in low light, or at oblique angles — will limit matching accuracy. This system is a decision-support tool for trained operators, not an automated judgment system. All HIGH-confidence sightings should still be manually verified by the operator before any action is taken.

---

## 19. Future Scale Considerations

- **5–10 cameras**: Extend the camera selection list; no architectural change needed if processing time remains acceptable.
- **Campus-wide (208 cameras)**: Requires parallelized processing across camera groups; likely needs a query queue and async result delivery.
- **Real-time live tracking**: Now in-scope for this feature. Future scale consideration is expanding to more than 3 simultaneous live streams.
- **Unknown person tracking**: Requires population-level indexing of all detected persons, not just enrolled ones — privacy and regulatory implications must be addressed.
- **Automated alerts**: If a queried person appears, the system could notify operators automatically — requires a monitoring loop and alert delivery mechanism.
- **Integration with attendance or access control systems**: Export format should be designed to be machine-readable (JSON/CSV in addition to PDF) to enable future integration.
- **Multi-query / batch mode**: Allowing investigators to submit several persons at once, or to search the same person across a wider date range in one operation.
- **Confidence threshold auto-tuning**: As more labeled outcomes accumulate, the threshold could be adjusted based on historical false positive / false negative data.

---

## Clarifications

### Session 2026-04-16

### Session 2026-04-17

- Q: Should the feature support real-time live streaming, historical recorded footage search, or both? → A: Both modes. Operator chooses: Real-Time Mode (live, low-latency) or Historical Search Mode (time-window search over recordings).
- Q: How does the operator configure and select camera sources? → A: Pre-configured list (cameras.yaml) plus runtime manual entry — operator can type a webcam device index, IP camera RTSP URL, or DVR channel RTSP URL directly, with a required display name. System validates reachability before query starts. Context: demo/proposal phase — flexibility to use laptop webcam, IP cam, or DVR without config file edits is critical.
- Q: What does the operator see during a Real-Time tracking session? → A: Live video feed with bounding box and confidence label overlaid on the detected person, plus a live sighting log panel beside the video that updates immediately on each detection (camera name, timestamp, confidence score, label).
- Q: What is the maximum acceptable detection latency for Real-Time Mode? → A: ≤ 2 seconds end-to-end — from person appearing in frame to bounding box on screen and log entry appearing. This is the primary demo latency target on the current GPU hardware.
- Q: When the enrolled person is detected in real time, how does the system alert the operator? → A: Visual highlight (flash/colour accent on the new log entry) + short audio beep on each confirmed sighting. UNCERTAIN sightings appear in the log silently without the audio alert.
- Q: How are multiple camera feeds arranged on screen during a Real-Time session? → A: All selected cameras displayed simultaneously side by side in a single window (grid/row layout) — all feeds visible at the same time so the operator can watch cross-camera movement live.

- Q: What is the minimum number of cameras per query — 1 or 2? → A: Minimum 1 camera is supported, but the primary value and the demo scenario require 2 or more cameras for cross-camera tracking to be demonstrated.
- Q: Should the POC implement two distinct roles or a single authorized role? → A: Two roles — **Operator** (query, view, export) and **Admin** (configure threshold, manage enrollment, view audit log).
- Q: How should simultaneous queries be handled? → A: Single query at a time — reject concurrent queries with a clear "system busy" message. Additionally: the 60s hard SLA was flagged as too strict; processing time should scale with the time window, with a progress indicator shown throughout. The primary output is a professional Movement Tracking Report (person identity, route timeline, thumbnails, plain-language summary, query metadata) generated as a PDF at the end of each query.
- Q: Should sightings below the confidence threshold be hidden or shown with an UNCERTAIN label? → A: Show with an explicit UNCERTAIN label in a dedicated "Uncertain Sightings" section at the bottom of the report, visually separated from confirmed matches.
- Q: What personal information should the Movement Tracking Report include for an enrolled person? → A: Name, profile photo, role/department, and student/staff ID — as a compact identity header only. The tracking information (movement timeline, route, thumbnails) is the primary content of the report.

---

## User Scenarios & Testing

### User Story 1 — Follow Known Person Across Corridor Route (Priority: P1)

An operator needs to verify whether a specific enrolled person (e.g., a student or staff member) passed through a known corridor route at a specific time, following a reported incident.

**Why this priority**: This is the core value of the feature. All other stories depend on this working first. It is the demo scenario and the minimum viable deliverable.

**Independent Test**: Select one enrolled person, select 3 cameras on a known route, set a 1-hour time window containing a known recorded pass. Verify that the sightings list returns the correct person at the correct cameras in the correct order, with thumbnails that visually confirm identity.

**Acceptance Scenarios**:

1. **Given** an enrolled person walked through 3 cameras in sequence at known times, **When** an operator queries those cameras over a window containing those times, **Then** the system returns 3 sightings in chronological order with HIGH or MEDIUM confidence.
2. **Given** a different enrolled person did not appear in the same footage, **When** an operator queries for that second person over the same window, **Then** the system returns "no sightings above confidence threshold found".
3. **Given** one of the 3 cameras has corrupted footage, **When** the query is submitted, **Then** the system returns results for the 2 available cameras and clearly flags the unavailable camera in the summary.

---

### User Story 2 — Review and Export Sightings Report (Priority: P2)

After running a query, the operator needs to export the sightings as a portable record that can be shared with school leadership or kept on file for an incident investigation.

**Why this priority**: Stakeholders will want a tangible artifact — a document they can print, file, or share. This story is needed for the demo to feel complete, but the core detection works without it.

**Independent Test**: After a successful query returning at least 2 sightings, trigger the export function. Verify that the resulting file includes all sightings, thumbnails, confidence scores, camera names, timestamps, and the query metadata (operator, person, time window).

**Acceptance Scenarios**:

1. **Given** a query returned 3 sightings, **When** the operator triggers export, **Then** a PDF is generated containing all 3 sightings with thumbnails, timestamps, confidence scores, and summary header.
2. **Given** a query returned 0 sightings, **When** the operator triggers export, **Then** the exported file clearly states "no sightings found" with query metadata included.

---

### User Story 3 — Audit Trail Verification (Priority: P3)

A security administrator needs to verify that all tracking queries are logged and that the system provides an auditable record of who searched for whom and when.

**Why this priority**: Necessary for trust, compliance, and accountability. Lower priority than detection itself, but must be present before any real-world operational use.

**Independent Test**: Run 3 queries as operator A, then check the audit log as administrator. Verify that all 3 queries appear with correct operator identity, person queried, cameras, time window, and result count.

**Acceptance Scenarios**:

1. **Given** operator A ran a query at 14:32, **When** an administrator views the audit log, **Then** the entry shows: operator A's identity, the person queried, selected cameras, time window, submission time 14:32, and number of results returned.
2. **Given** an unauthorized user attempts to run a query, **When** the attempt is made, **Then** the system blocks the query and records an access denial event in the audit log.

---

### Edge Cases

- What happens when the enrolled person's face is not visible (turned away from camera) — does the body-only match return a confidence score, and is it labelled appropriately?
- How does the system behave when the operator selects a time window of 0 minutes (start = end)?
- What happens if the enrolled person appears 5 times on the same camera within the window — are 5 separate sightings returned, or does the system attempt to collapse them?
- What happens if the reference profile image shows the person at a different age than the footage — does confidence degrade gracefully?

---

## Requirements

### Functional Requirements

*(See Section 9 above — FR-001 through FR-014)*

### Key Entities

- **Enrolled Person Profile**: A registered individual with at least one reference image (face or full-body). Attributes: profile ID, name, profile photo, role/department, student/staff ID, reference images (one or more), enrollment timestamp, enrolling operator.
- **Camera**: A video source registered in the system or entered manually at runtime. Attributes: camera ID, display name, physical location label, source type (`webcam` / `ip_camera` / `dvr_channel`), source value (device index or RTSP URL), stream accessibility status. Pre-configured cameras live in `cameras.yaml`; runtime-entered cameras are ephemeral (not persisted unless the operator saves them).
- **Query**: A single tracking request submitted by an operator. Attributes: query ID, operator, person profile, selected cameras, time window, submission time, result count, status.
- **Sighting**: A single candidate match returned by the system. Attributes: sighting ID, query ID, camera, timestamp, confidence score, confidence label, evidence thumbnail reference.
- **Audit Log Entry**: An immutable record of a completed or attempted query. Attributes: all Query fields plus completion time and export-triggered flag.

---

## Success Criteria

### Measurable Outcomes

- **SC-001**: An operator can run a 3-camera query, see a progress indicator throughout, and receive a completed Movement Tracking Report upon completion. Processing time scales with window length and must be communicated to the operator.
- **SC-002**: In a controlled demo scenario, at least 80% of actual passes by an enrolled person through selected cameras are returned as HIGH or MEDIUM confidence sightings.
- **SC-003**: No more than 1 false HIGH-confidence sighting is returned for an enrolled person who did not appear in the queried footage.
- **SC-004**: 100% of submitted queries are captured in the audit log with all required fields.
- **SC-005**: The exported report is fully self-contained — all sightings, thumbnails, and query metadata are present without requiring system access to interpret.
- **SC-006**: All sightings below the confidence threshold appear in a dedicated "Uncertain Sightings" section, visually separated from confirmed matches. Zero uncertain sightings are silently included in the confirmed section.
- **SC-007**: In Real-Time Mode, the detection overlay and live log entry appear within ≤ 2 seconds of the person entering frame — observable and verifiable during the stakeholder demo.
