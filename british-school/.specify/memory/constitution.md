<!--
SYNC IMPACT REPORT
==================
Version change: 1.0.1 → 2.0.0
Bump type: MAJOR — complete governance redefinition. All prior principles removed or superseded.
The v1.0.x constitution governed a people-counting POC focused on RTSP latency and GPU inference.
v2.0.0 redefines the project as a stakeholder-approval-phase biometric AI surveillance system with
three capabilities (face attendance, multi-camera tracking, smart person search), strict scope
control, POC recovery law, biometric security governance, and a 3-working-day delivery deadline.

Principles renamed / redefined:
  I.   Latency & Frame Integrity First         → I.  Approval-First Delivery (NON-NEGOTIABLE)
  II.  Incremental AI Complexity               → II. Scope Boundary Law (NON-NEGOTIABLE)
  III. GPU-First Inference                     → III. POC Recovery and Redesign Law
  IV.  Single Responsibility Modules           → IV. Modular Architecture Law
  V.   Observability & Graceful Degradation    → V.  Reliability and Evidence Law

Sections added (new in v2.0.0):
  § Mission and Phase Intent
  § Capability Roadmap Law
  § Minimal Approval-Ready Feature Definition
  § Controlled Enrollment and Data Usage Law
  § Face Recognition / Attendance Governance
  § Multi-Camera Tracking / Person Follow-Up Governance
  § Smart Person Search Governance
  § Scale-Aware Infrastructure Rules
  § Security and Privacy Rules
  § Deadline-Aware Delivery Rules
  § Testing and Promotion Gates
  § Code Quality and Maintainability Standards
  § Documentation Standards
  § Git / PR / Release Workflow
  Appendices A–O (templates, checklists)

Sections removed (no longer applicable at this phase):
  Hardware & Platform Standards (content absorbed into Scale-Aware Infrastructure Rules)
  Scaling Constraints (absorbed into Scale-Aware Infrastructure Rules)

Templates reviewed:
  ✅ .specify/templates/plan-template.md  — Constitution Check section present; gates updated by governance
  ✅ .specify/templates/spec-template.md  — Mandatory sections align with approval-phase principles
  ✅ .specify/templates/tasks-template.md — Phase structure aligns with phased capability roadmap
  ℹ  No .specify/templates/commands/ directory found — no command files to update

Deferred TODOs:
  None. All fields resolved from project context and user input.
  DVR IP: <private-ip> (retained from v1.0.x; verify against live environment)
-->

# Smart Campus AI CCTV Constitution

**Version**: 2.0.0 | **Ratified**: 2026-03-11 | **Last Amended**: 2026-04-09
**Change**: MAJOR — complete redefinition for stakeholder-approval phase; biometric governance added;
POC recovery law added; scope boundary law added; all v1.0.x latency-focused principles superseded.

---

## § 1 · Mission and Phase Intent

**Rationale**: Without an explicit statement of current-phase intent, engineers naturally
drift toward building the full system. This section makes the phase contract explicit and
legally binding within this repository.

The project exists to deliver an AI video analytics layer on top of the school's existing
CCTV infrastructure, providing operationally meaningful intelligence — starting with
face-based attendance, cross-camera person tracking, and smart person search — without
requiring replacement of existing hardware.

**The current phase is the Stakeholder-Approval Phase.** Its sole objective is to win
stakeholder confidence within a 3-working-day window by demonstrating a small number of
highly convincing, tightly scoped, repeatable capabilities.

- The current phase MUST NOT be treated as a production launch.
- The current phase MUST NOT attempt to prove full campus-wide readiness.
- Success in this phase means credibility, clarity, feasibility, and stakeholder confidence
  — NOT broad coverage, NOT 256-camera readiness, NOT unrestricted tracking capability.
- A small number of strong capabilities MUST be preferred over many weak or incomplete ones.
- The broader smart-campus surveillance suite (anomaly detection, weapon detection, license
  plate recognition, crowd analytics, heatmaps, behavior analytics) is explicitly OUT OF
  SCOPE for this phase. Any such expansion requires formal scope approval per § 20.

**Long-Term Target Environment** (post-approval, not current):
approximately 256 cameras, 16 DVRs, 16 cameras per DVR, centralized GPU server, full AI pipeline.

---

## § 2 · Scope Boundary Law (NON-NEGOTIABLE)

**Rationale**: Feature creep is the primary risk to a 3-day approval deadline. This section
creates hard boundaries that cannot be crossed without explicit governance approval.

### Currently In Scope (Approval Phase)

- Face recognition–based attendance on one to three selected entry-zone cameras.
- Constrained multi-camera person follow-up / re-identification across two to three selected
  cameras along a known corridor or camera transition path.
- Smart person search (Phase C — may begin only after Phase A and Phase B are convincing).
- Controlled enrollment dataset usage (professional face + full-body images).
- Basic operator-facing output: attendance log, tracked journey display, search results.

### Allowed Only Later (MVP Phase — post-approval)

- Expanding attendance to all campus entry points.
- Expanding tracking to full DVR coverage.
- Web dashboard with multi-view layout.
- Full DVR integration (all 16 DVRs).
- Alert and notification system.
- Persistent database for attendance history.

### Allowed Only Later (Scale-Up Phase — post-MVP)

- 256-camera coverage.
- Real-time crowd analytics.
- Anomaly detection.
- Automated alerting to external systems.
- License plate recognition.
- Any feature requiring dedicated GPU clusters.

### Explicitly Out of Scope Unless Formally Approved

- Weapon detection.
- License plate recognition.
- Crowd heatmaps.
- Full behavior analytics.
- General surveillance intelligence suites.
- Facial emotion or demographic analysis.
- Any unrelated smart-campus module (access control, HVAC, energy).
- Any feature whose addition demonstrably weakens Phase A or Phase B delivery confidence.

### Feature Creep Prevention Rule

Any new feature request MUST be evaluated against the following gate before work begins:

1. Does this feature contribute directly to Phase A, Phase B, or Phase C approval goals?
2. Can it be completed and convincingly demonstrated within the remaining deadline?
3. Does adding it risk destabilizing an already-working capability?

If any answer is NO, the feature MUST be deferred. This evaluation MUST be documented in
the relevant spec or plan file under a "Scope Evaluation" section.

---

## § 3 · Approval-First Delivery Law (NON-NEGOTIABLE)

**Rationale**: The most common failure mode for demo-phase projects is choosing breadth
over depth. This section legally enforces depth-first, credibility-first delivery.

- The short-term goal is stakeholder approval, NOT broad technical coverage.
- Limited-camera demonstrations ARE acceptable and preferred if they are strong, honest,
  and repeatable.
- Every feature presented to stakeholders MUST be demonstrable under controlled conditions.
- Every feature MUST have clearly documented constraints and assumptions visible to reviewers.
- No feature MUST be presented as "working" without measured evidence supporting that claim.
- Clarity, reliability, and confidence MUST take precedence over feature count at all times.
- A single feature that works 95% of the time in a controlled scenario is MORE valuable
  than three features that work 60% of the time in uncontrolled conditions.
- All demo scenarios MUST be scripted, tested in advance, and reproducible on demand.
- The phrase "it usually works" is a promotion-blocking statement. Promotion requires evidence.

**Compliant behavior**: "We demonstrate attendance recognition for 12 enrolled staff members
entering through one door. Recognition rate: 94% in our controlled test. Here is the evidence log."

**Violation**: "We have face recognition, tracking, and search running on multiple cameras.
It's a bit rough but shows the concept." — broad claim without evidence; MUST NOT be presented.

---

## § 4 · POC Recovery and Redesign Law

**Rationale**: Sunk-cost attachment to failing POCs is a common engineering failure mode.
This section explicitly authorizes redesign, replacement, and scope reduction as first-class
responses to inadequate POC results.

- Current POCs (POC 1: single-camera attendance, POC 2: 2-camera tracking) are validation
  assets, NOT architecture commitments. They MUST NOT be treated as sacred starting points.
- An inaccurate POC MUST NOT be promoted to stakeholders. Showing a poor result as if it
  were a working feature destroys credibility.
- **POC 2 (multi-camera tracking) is currently insufficient.** It MUST be treated as a
  redesign candidate until it produces results meeting the criteria in Appendix H.
- Redesign, replacement, or reduced-scope reframing of any POC IS EXPLICITLY ALLOWED AND
  ENCOURAGED when the POC fails to meet its measurable success criteria.
- A technically credible constrained demonstration MUST be preferred over a generalized
  prototype that does not work reliably.
- All failed assumptions MUST be documented in a `failures.md` or equivalent section within
  the relevant spec directory before redesign begins.
- Any POC promoted to "approval-ready" status MUST meet ALL criteria in the relevant
  success criteria template (Appendices G, H, I).
- Reducing the scope of a POC (e.g., from 2 cameras to 1 camera with better accuracy) IS
  a valid and constitutionally compliant response to a failing prototype.

**Compliant behavior**: "POC 2's re-ID approach using appearance features alone is unreliable.
We are redesigning it to use a camera-zone handoff model on a single known corridor with 2
cameras. This constrained version is demonstrable with 85% accuracy."

**Violation**: "POC 2 doesn't work well but we'll show it anyway and explain the issues
during the demo." — promoting a failing POC is a constitution violation.

---

## § 5 · Capability Roadmap Law

**Rationale**: Without a defined order, all three capabilities will be attempted simultaneously,
resulting in none being convincing. This section enforces disciplined sequential delivery.

### Phase A — Face Recognition Attendance (CURRENT PRIORITY)

Face-based attendance tracking in a controlled scenario:
- Enrolled identities recognized at one to three selected entry-zone cameras.
- Attendance log generated with timestamps, identity, and confidence score.
- Unknown / uncertain matches handled transparently.
- This phase MUST produce convincing, evidence-backed results before Phase B begins.

### Phase B — Constrained Multi-Camera Person Follow-Up (SECOND PRIORITY)

Cross-camera person tracking across two to three selected cameras:
- Cameras along a known corridor, entrance path, or camera transition route.
- Valid tracked journeys produced with camera-to-camera handoff evidence.
- Uncertain links disclosed; false continuity actively prevented.
- Phase B MUST NOT begin until Phase A meets its success criteria in Appendix G.
- Phase B MUST NOT destabilize Phase A. Face attendance MUST remain functional.

### Phase C — Smart Person Search (THIRD PRIORITY)

Person search using known visual clues:
- Search by face, full-body image, clothing color, carried item, or appearance description.
- Ranked results with confidence scores from a selected camera subset.
- Phase C MUST NOT begin until Phase B meets its success criteria in Appendix H.
- Phase C MUST NOT destabilize Phases A or B.
- Phase C is important but MUST be deferred if Phases A and B are not yet convincing.

### Roadmap Enforcement Rules

- Starting Phase B or Phase C work while Phase A is unstable is a constitution violation.
- "Parallel exploration" of later phases during current-phase instability is prohibited
  unless the work is fully isolated in a separate branch and does not consume approval-phase
  delivery time.
- Each capability MUST build on validated foundations, not on assumptions.

---

## § 6 · Minimal Approval-Ready Feature Definition

**Rationale**: Without a clear definition, engineers may promote features that "kind of work"
to stakeholder demos, risking credibility. This section defines the minimum standard.

A feature is approval-ready if and only if ALL of the following are true:

1. **Operational meaning**: It solves a visible, real user problem (not merely a technical demo).
2. **Repeatability**: It works reliably in a controlled, defined scenario on repeated runs.
3. **Visible evidence**: It produces output that a non-technical stakeholder can observe and
   understand (attendance log, tracked path visualization, search result list).
4. **Honest uncertainty handling**: Low-confidence or uncertain results are flagged as such,
   not silently discarded or presented as confident matches.
5. **Measurability**: Its performance can be stated with a number (e.g., recognition rate,
   false-match rate, latency).
6. **Explainability**: A stakeholder can understand in two sentences what it does, what it
   does not do, and under what conditions it works.
7. **Operational meaning**: It is not merely a technical experiment. It must answer the
   question: "What does this mean for running the school?"

### Minimal Compliant Examples

**Face Attendance (Phase A)**: Attendance by face recognition on one or two selected entry
cameras with enrolled staff identities. Produces a timestamped log. Confidence threshold
visible. Unknown faces logged separately. Recognition rate ≥ 90% on enrolled identities
in the controlled test scenario.

**Person Follow-Up (Phase B)**: A known person walking from Camera A through Camera B
(known corridor) is correctly identified as the same person. The tracked journey is visible.
Two to three false-continuity rejections are shown. Handoff confidence scores visible.
Correct continuity rate ≥ 80% on the defined test route.

**Person Search (Phase C)**: Querying for "person in red shirt carrying black bag" returns
ranked results from a camera subset. Top-3 recall on enrolled profiles ≥ 75%. Results show
confidence scores and source cameras.

---

## § 7 · Controlled Enrollment and Data Usage Law

**Rationale**: The available professional paired images are a strategic asset that must be
used honestly and to maximum effect, without overstating what they prove.

### Permitted Uses

The available high-quality professional face and full-body images of school staff MAY be used as:

- A controlled enrollment dataset for Phase A (face recognition attendance).
- Identity profiles and reference gallery for Phase A and Phase B demos.
- Re-identification reference embeddings for Phase B (person follow-up experiments).
- Appearance attribute extraction (clothing color, body shape, carried items) for Phase C.
- Ground-truth labels for measuring POC accuracy in controlled test runs.

### Mandatory Limitations — Must Be Documented

The following limitations MUST be explicitly documented in every spec, plan, and demo
presentation that references this dataset:

- These images were taken by a professional camera in controlled lighting. They do NOT
  represent real CCTV conditions (angle, distance, motion blur, low light, occlusion).
- Performance measured using these images MUST NOT be stated as representative of
  uncontrolled real-world CCTV performance.
- Enrollment-to-recognition accuracy achieved in the controlled test does NOT predict
  production accuracy on the live camera feed.
- Any claim about system capability MUST be bounded: "In our controlled test using
  professional reference images and a selected camera, recognition rate was X%."

### Smart Usage Recommendations

The following approaches are constitutionally compliant and strategically recommended:

- **Enrollment augmentation**: Use paired full-body images to extract appearance embeddings
  alongside face embeddings, strengthening re-ID in Phase B.
- **Side-by-side demo**: Show the reference image alongside the CCTV detection result to
  make the enrollment-to-recognition link visually clear for stakeholders.
- **Known-route test**: Walk an enrolled person through the known 2-camera corridor;
  show the reference image, the camera detections, and the matched identity side-by-side.
- **Search demo**: Use the full-body reference image as the search query; show the
  system retrieving that person from camera footage.

These recommendations are compliant but carry the assumption that the professional images
provide a better-than-real-world enrollment baseline. This assumption MUST be disclosed.

---

## § 8 · Architecture Laws

**Rationale**: Tightly coupled POC code cannot scale and cannot be safely extended without
regressions. Separation from the first implementation prevents costly rewrites later.

### Mandatory Module Separation

The system MUST maintain separation between the following domains. Each domain MUST be
independently testable and MUST NOT contain logic from another domain:

- **Video Ingestion**: RTSP stream acquisition, frame buffering, DVR connectivity. No AI.
- **DVR Integration**: DVR-specific RTSP URL generation, credential management, channel mapping.
- **AI Inference**: Model loading, GPU inference execution, raw detection output. No business logic.
- **Face Recognition**: Face detection, embedding extraction, gallery lookup, match scoring.
  No attendance logic.
- **Attendance Logic**: Recognition event aggregation, time-window deduplication, attendance
  record creation. No camera or stream logic.
- **Re-identification / Tracking Logic**: Appearance embedding, cross-camera match scoring,
  journey assembly. No display logic, no attendance logic.
- **Person Search Logic**: Query processing, similarity ranking, result aggregation.
  NOT coupled to any single demo scenario.
- **Storage**: Enrollment gallery, attendance records, tracked journeys, search indexes.
- **API / Output Layer**: Serving results, attendance log output, search result rendering.
- **UI / Display**: Visualization only. No AI, no business logic.

### Coupling Prohibitions

- Business logic MUST NOT appear in controllers, display code, or entry-point scripts.
- Camera stream handling MUST NOT call attendance decision functions directly.
- Tracking logic MUST NOT call display or UI functions directly.
- Person-search logic MUST NOT be hardcoded to a specific demo scenario or camera pair.
- Any module that violates single responsibility MUST be flagged in Complexity Tracking
  before implementation proceeds.

### Scalability Without Overbuilding

- Core domain modules MUST NOT hardcode camera counts, DVR counts, or specific camera IDs.
- Camera and DVR configuration MUST be externalized to configuration files.
- The current demo using 1–3 cameras MUST NOT require architectural changes to scale to
  16 or 256 cameras. Only configuration changes should be needed.
- Scalability infrastructure (load balancers, distributed queues) MUST NOT be built now.
  The architecture must merely not prevent them later.

### Code Category Separation

Three code categories MUST be physically separated in the repository:

- `poc/` or `experiments/`: Exploratory code. Not trusted. Not promoted.
- `src/validated/` or equivalent: Code that has passed promotion gates. Trusted.
- `src/approval-ready/` or equivalent: Code meeting all approval-phase criteria. Demo-safe.

Experimental logic MUST NOT silently call or depend on trusted-path code without an
explicit integration review.

---

## § 9 · Face Recognition / Attendance Governance

**Rationale**: Face recognition attendance involves biometric identity. Incorrect claims
(false acceptance, false rejection, phantom attendance) have direct operational consequences.
This section enforces safe, auditable, honest attendance behavior.

### Enrollment

- Only explicitly enrolled identities with verified reference images MAY be matched.
- Enrollment MUST require at minimum: one high-quality frontal face image, a verified
  name/ID string, and an enrollment timestamp.
- Enrollment MUST be stored in a protected gallery. Gallery files MUST NOT be publicly
  accessible.
- Enrollment additions and deletions MUST be logged with operator identity and timestamp.

### Recognition vs. Attendance Decision

- A recognition event (face detected + embedding matched) is NOT the same as an attendance
  record. This distinction MUST be enforced in code and documentation.
- An attendance record MUST require: recognition event + confidence above threshold +
  time-window validation + duplicate suppression check.

### Confidence Thresholds

- All confidence thresholds MUST be externalized to configuration. No magic values in code.
- A match below the configured acceptance threshold MUST be treated as "unknown" or
  "uncertain" — never silently promoted to a confirmed identity.
- A match above the threshold but below a "high-confidence" secondary threshold SHOULD
  be flagged for human review in the attendance log.

### False Acceptance and False Rejection

- False acceptance (incorrect identity assigned) is MORE DANGEROUS than false rejection
  (correct identity missed). The acceptance threshold MUST be tuned to minimize false
  acceptances at the cost of some false rejections.
- False acceptance rate MUST be measured and documented before any promotion gate.
- Any feature that reduces false acceptance rate at the cost of increased false rejection
  rate SHOULD be preferred during the approval phase.

### Duplicate Attendance Suppression

- A single identity MUST NOT produce more than one attendance record within a configurable
  time window (default: 10 minutes). This window MUST be externalized to configuration.
- Duplicate suppression MUST be applied per identity, not per camera.

### Uncertain Match Handling

- Faces below the minimum confidence threshold MUST be logged as "unknown" with the
  captured frame reference. They MUST NOT be discarded silently.
- Operators MUST be able to review unknown-face logs.

### Auditability

- Every attendance record MUST log: identity, recognition confidence, timestamp, camera ID,
  and frame reference (snapshot or frame ID).
- Attendance logs MUST be immutable append-only records in the approval-phase prototype.
- Attendance logs MUST be available for export or review by an authorized operator.

### Evidence Retention

- Frame snapshots at recognition events MUST be retained for a configurable retention period.
- Retention defaults MUST comply with any applicable school data protection policy.
- Evidence MUST NOT be shared outside the authorized review context.

### Presentation Rules

- Attendance outputs presented to stakeholders MUST clearly show: identity, confidence, time.
- The demo MUST include at least one honest "uncertain / unknown" example — never hide failures.
- The presentation MUST state: "This was tested with N enrolled identities under controlled
  conditions. Production performance may differ."

---

## § 10 · Multi-Camera Tracking / Person Follow-Up Governance

**Rationale**: Cross-camera re-identification is technically difficult. Overclaiming continuity
accuracy destroys stakeholder trust faster than admitting limitations.

### Current Goal

The current goal is constrained cross-camera person follow-up along a known route — NOT
full unrestricted campus-wide tracking. This distinction MUST appear in all documentation
and demos.

### Camera Selection

- For the approval phase, tracking MUST be demonstrated on a pre-selected camera pair or
  triplet with a known spatial relationship (adjacent cameras on a corridor or route).
- Cameras MUST be selected based on actual testing, not assumed coverage.
- The selected cameras MUST be documented in the spec with their spatial relationship stated.

### Handoff Logic

- A cross-camera match is valid only if: appearance similarity exceeds configured threshold
  AND time elapsed since last camera appearance is within a configured maximum transit window.
- Both the similarity threshold and transit window MUST be externalized to configuration.
- A handoff outside the valid transit window MUST be rejected as a false continuity risk.

### Re-identification Confidence

- Every cross-camera identity link MUST carry a confidence score.
- Scores below the configured re-ID threshold MUST be shown as "uncertain link" — not
  asserted as confirmed identity continuity.
- The best matching candidate MUST be shown alongside its score, not presented as certain.

### False Continuity Prevention

- Two different identities must NOT be merged into one tracked journey.
- If appearance similarity is ambiguous (multiple candidates within threshold), the link
  MUST be flagged as unresolved rather than defaulting to the top candidate.
- False continuity rate MUST be measured and documented before any promotion gate.

### Valid Tracked Journey Definition

A tracked journey is valid and promotion-ready if:
- It includes at least two camera sightings with matching identity links above threshold.
- Each link has a documented confidence score.
- The spatial and temporal sequence is plausible (correct corridor direction, valid timing).
- The journey can be replayed or visualized for stakeholder review.

### Campus-Wide Tracking Prohibition

The project MUST NOT claim reliable campus-wide tracking or 256-camera tracking readiness
in the current phase. Any such claim MUST be challenged as a constitution violation.

---

## § 11 · Smart Person Search Governance

**Rationale**: Person search is the most technically ambitious of the three capabilities.
Overcomplicating it early will jeopardize the approval deadline.

### Conceptual Definition

Smart person search allows an operator to find instances of a specific person across camera
footage by providing known visual clues: a face image, a full-body image, clothing description,
carried-item description, or a combination of appearance attributes.

### Acceptable Input Types (Phase C)

- A face image (from enrollment gallery or external photo).
- A full-body image (from enrollment gallery or external photo).
- Clothing color descriptor (e.g., "red shirt," "blue jacket").
- Carried-item descriptor (e.g., "black backpack," "white bag").
- Combination of the above.
- Natural language description MAY be explored as a later enhancement but is NOT required
  for approval-phase Phase C.

### Matching Strategy

- Face-based queries MUST use the same embedding and gallery lookup used in Phase A.
- Body/appearance-based queries MUST use appearance embedding similarity or attribute
  classification — which approach is used MUST be documented in the spec.
- Results MUST be ranked by descending confidence/similarity score.
- The number of results returned and the minimum score threshold MUST be configurable.

### Confidence and Uncertainty Disclosure

- Search results MUST show the similarity score and source camera for each result.
- Results below a configured minimum score MUST NOT be shown or MUST be clearly marked
  as low-confidence.
- The search interface MUST state the camera subset and time range searched.
- The system MUST NOT claim to have searched all cameras if only a subset was searched.

### Architectural Separation

- Person search logic MUST be a distinct module, not embedded in tracking or attendance modules.
- The search module MUST accept a query object and return a ranked result list — it MUST NOT
  be coupled to a specific demo UI or scenario.

### Phase C Scheduling

- Phase C MUST NOT be started while Phase A or Phase B are failing their success criteria.
- Phase C work MUST NOT consume delivery time needed for Phase A or Phase B.
- Phase C is constitutionally deferred if the 3-day deadline is at risk.

---

## § 12 · Scale-Aware Infrastructure Rules

**Rationale**: Demo-phase code frequently contains hardcoded values that make scaling
prohibitively expensive. This section prevents that technical debt from forming.

### DVR Abstraction

- DVRs MUST be represented as abstract camera sources, not as hardcoded IP addresses in
  domain logic. DVR IPs and port numbers MUST appear only in configuration files.
- Camera channel mapping MUST be defined in configuration (e.g., `cameras.yaml` or
  `config.json`), not in source code.
- Current known DVR: `<private-ip>`. This value MUST appear only in configuration.

### Configuration-Driven Camera Onboarding

- Adding a new camera or DVR MUST require only a configuration change — not a code change.
- The configuration schema MUST support at minimum: camera ID, DVR IP, channel number,
  RTSP URL template, spatial zone assignment, and feature assignment (attendance / tracking / search).

### No Camera-Count Assumptions in Core Logic

- Core domain logic (attendance, tracking, search) MUST NOT assume a fixed number of cameras.
- Loops over camera streams MUST be driven by the configuration list, not by hardcoded integer limits.
- Batch inference patterns MUST be used such that adding cameras only increases batch size,
  not code complexity.

### Throughput Awareness

- The architecture MUST support sub-stream ingestion (480p, ~15fps per camera) as the primary
  input for AI processing. Full-resolution streams are for DVR recording only.
- At 256 cameras × 480p × 15fps, total ingestion load is approximately 100–110 Mbps.
  Design decisions MUST NOT assume lower load than this for future phases.
- Single-frame inference is acceptable for 1–3 camera demos. Batch inference MUST be the
  documented path for scaling.

### Target Hardware Reference (for planning, not current requirement)

- GPU: NVIDIA RTX 6000 Ada 48GB (primary) or 2× RTX 4090 (budget alternative).
- CPU: 2× Intel Xeon Silver 4314 (32 cores), 256GB DDR4 ECC.
- POC hardware: existing GPU workstation (RTX 2080 Ti minimum).
- Python 3.10+, CUDA 12.7+, ultralytics ≥8.2, supervision ≥0.21, opencv-python ≥4.8.

---

## § 13 · Security and Privacy Rules

**Rationale**: This system processes biometric identity data and surveillance footage of
school staff and students. Failures here are legal, ethical, and reputational risks —
not merely technical ones. Privacy protections apply from the first line of code.

### Role-Based Access Control

- The system MUST implement at minimum two roles: `operator` (read-only + attendance review)
  and `admin` (enrollment, configuration, export).
- Raw video access and biometric data export MUST require `admin` role.
- All access control rules MUST be enforced at the API / service layer, not only in the UI.

### Least Privilege

- Each system component MUST have access only to the resources it requires.
- The AI inference module MUST NOT have direct database write access.
- The display / UI layer MUST NOT have access to raw biometric embeddings.

### Audit Logging

- All of the following MUST be logged with timestamp, operator identity, and action:
  enrollment additions and deletions, attendance record access, search queries executed,
  configuration changes, and raw footage or snapshot exports.
- Audit logs MUST be append-only and tamper-evident in all phases beyond POC.

### Biometric Data Protection

- Face embeddings and full-body appearance embeddings are biometric data. They MUST be
  stored in a dedicated, access-controlled store separate from general application data.
- Biometric data MUST NOT be written to standard application logs.
- Biometric data MUST NOT be transmitted over unencrypted connections in any phase.
- In POC phases, local storage of biometric data is acceptable but MUST use file-level
  access controls. Shared or publicly accessible paths are prohibited.

### Surveillance Data Protection

- Raw captured frames containing identifiable persons MUST be stored in access-controlled
  paths and MUST NOT be written to publicly accessible directories.
- Retained evidence frames MUST have a defined retention period. Frames beyond retention
  MUST be deleted automatically or flagged for deletion.

### No Hardcoded Secrets

- Passwords, API keys, DVR credentials, and enrollment gallery paths MUST NOT be hardcoded
  in source code. They MUST be externalized to environment variables or secrets files
  excluded from version control via `.gitignore`.
- Any committed secret is a critical security violation requiring immediate remediation.

### Demo and POC Phase Privacy

- Even during POC and demo phases, biometric data MUST NOT be shared in screenshots,
  presentation decks, or public documentation without explicit authorization.
- Demo footage and captured frames used as evidence MUST be stored locally and not uploaded
  to public services.
- Professional reference images of school staff used for enrollment MUST be treated as
  personally identifiable information (PII) at all times.

### Encryption Expectations

- At MVP phase: all stored biometric data and attendance records MUST be encrypted at rest.
- At scale-up phase: all inter-service communication MUST use TLS.
- At approval phase: file-level access control is the minimum acceptable protection.

---

## § 14 · Reliability, Evidence, and Validation Standards

**Rationale**: Unrepeatable demos are approval-killers. This section ensures every promoted
capability has been tested, measured, and is reliably demonstrable on demand.

### Measurable Reliability Targets (Approval Phase)

| Capability | Minimum Acceptance Threshold | Blocking if Below |
|---|---|---|
| Face attendance accuracy | ≥ 90% recognition rate on enrolled IDs | YES |
| Face false acceptance rate | ≤ 5% on non-enrolled faces | YES |
| Cross-camera correct continuity | ≥ 80% on defined test route | YES |
| Cross-camera false continuity | ≤ 10% on defined test route | YES |
| Recognition latency (face) | ≤ 3 seconds per recognition event | YES |
| Stream reconnection | ≤ 10 seconds after stream restoration | YES |
| Demo repeatability | ≥ 3 consecutive successful runs | YES |

These thresholds MUST be reconfigured upward for MVP phase. They represent the minimum
bar for approval-phase promotion, not production standards.

### Repeatability Requirements

- No feature MAY be declared approval-ready after fewer than 3 independent successful runs.
- "It worked once" is explicitly NOT sufficient for promotion.
- Variability between runs MUST be documented.

### Evidence Requirements

- Performance evidence MUST be recorded as structured logs, metric summaries, or video
  captures of the demo — not verbal assertions.
- Evidence MUST be attached to the relevant spec directory or PR before promotion review.

### Stream Failure Handling

- Stream disconnection MUST be detected within 5 seconds.
- Reconnection MUST be automatic, without operator action, within 10 seconds of restoration.
- Counts, tracks, and attendance state accumulated before disconnection MUST be preserved.
- Disconnection events MUST produce a visible indicator — never silent failure.

### Degraded Mode Behavior

- If the AI inference pipeline fails, the system MUST continue in a reduced mode (e.g.,
  video display only) rather than crashing.
- The degraded state MUST be visible to the operator.

### Observability Requirements

- Recognition events, match scores, and frame rates MUST be logged to console or file.
- At minimum, per-minute summaries of recognition events and unknown-face counts MUST be logged.
- Health check endpoints or status displays MUST be available in approval-phase code.

---

## § 15 · Deadline-Aware Delivery Rules

**Rationale**: 3 working days is an extremely short timeline. Failure to acknowledge this
explicitly leads to over-engineering and missed deliveries.

- The current 3-day deadline REQUIRES focusing ONLY on the highest-value proof items.
  All other work is deferred without exception.
- Under deadline pressure, the team MUST optimize for credibility and demo quality —
  not for code completeness or architectural elegance.
- It IS acceptable and constitutionally correct to narrow the demo scope (e.g., to one
  camera, 5 enrolled persons, one corridor segment) if narrowing produces a more
  reliable and convincing result.
- A small, honest, highly convincing demo of one capability is worth more than a broad,
  unstable demo of three capabilities.
- Exaggerated claims of readiness that are not supported by measured evidence are
  CONSTITUTION VIOLATIONS. The consequence is stakeholder distrust, not approval.
- If on Day 2 Phase B (tracking) is unstable, the constitutionally correct decision is
  to show Phase A (attendance) alone — well, confidently, and honestly.
- Deadline pressure MUST NOT be used as justification for skipping evidence collection,
  suppressing failure logs, or presenting unvalidated results as validated.

---

## § 16 · Testing and Promotion Gates

**Rationale**: Without defined gates, features get promoted based on optimism rather than
evidence. Each gate below is a hard stop — the feature MUST NOT advance without it.

### POC 1 (Face Attendance) — Promotion Gate to "Approval-Ready"

All of the following MUST be satisfied:

- [ ] Recognition accuracy ≥ 90% on enrolled identities in controlled test (documented).
- [ ] False acceptance rate ≤ 5% on non-enrolled faces (documented).
- [ ] Duplicate suppression tested: same person does not generate two records within window.
- [ ] Uncertain matches handled: shown as "unknown," not discarded or promoted.
- [ ] Attendance log produced with correct identity, timestamp, camera ID, confidence.
- [ ] Demo run 3 times consecutively without failure.
- [ ] Assumptions and limitations documented in spec.
- [ ] No hardcoded secrets, no hardcoded paths, no hardcoded thresholds.

### POC 2 (Multi-Camera Tracking) — Promotion Gate to "Approval-Ready"

All of the following MUST be satisfied:

- [ ] Correct continuity rate ≥ 80% on the defined 2-camera test route (documented).
- [ ] False continuity rate ≤ 10% on the defined test route (documented).
- [ ] Failed assumptions from previous POC 2 version documented in `failures.md`.
- [ ] Camera pair and spatial relationship documented in spec.
- [ ] Handoff confidence scores visible in demo output.
- [ ] At least one rejected false-link shown during demo.
- [ ] Demo run 3 times consecutively without failure.
- [ ] Phase A (attendance) still functional — no regression introduced.

### Phase C (Smart Person Search) — Promotion Gate to "Approval-Ready"

All of the following MUST be satisfied:

- [ ] Top-3 recall ≥ 75% on enrolled profiles using the defined query types.
- [ ] Phase A and Phase B both passing their gates (no regression).
- [ ] Search results show confidence scores and source cameras.
- [ ] Low-confidence results flagged or excluded per configured threshold.
- [ ] Demo run 3 times consecutively without failure.
- [ ] Camera subset and time range searched documented in each result.

### Stakeholder Approval Gate

Before requesting stakeholder approval, ALL of the following MUST be true:

- [ ] At least Phase A is fully passing its promotion gate.
- [ ] All presented capabilities have been demo-run ≥ 3 consecutive successful times.
- [ ] All limitations and assumptions are documented and ready to present honestly.
- [ ] Evidence package (logs, metrics, demo video or notes) assembled in `specs/approval-evidence/`.
- [ ] No capability presented that has not passed its individual promotion gate.

### MVP Hardening Gate

Before moving from approval-phase demos to MVP hardening, the following MUST be true:

- [ ] Stakeholder approval formally received.
- [ ] All approval-phase POCs promoted to validated status.
- [ ] Architecture review completed confirming separation of modules.
- [ ] Security review confirming no hardcoded secrets, no unprotected biometric data.
- [ ] Scope of MVP phase formally agreed and documented.

### Regression and Bug Policy

- Any bug found during demo preparation MUST be logged immediately.
- Any bug that affects a promoted feature MUST become a regression test before the fix is merged.
- "It's a known issue" is not acceptable for approval-phase capabilities.

---

## § 17 · Code Quality and Maintainability Standards

**Rationale**: POC code that cannot be maintained or reviewed is a liability in stakeholder
demos and in MVP evolution.

- **Modular structure**: Every file MUST have a single clear responsibility. See § 8.
- **Naming conventions**: Module names, function names, and variable names MUST reflect
  their domain role. `run.py`, `model.py`, `main.py` are prohibited as top-level module names
  without a qualifying domain prefix (e.g., `attendance_run.py`, `face_model.py`).
- **No magic values**: All thresholds, timeouts, window sizes, confidence levels, and
  camera IDs MUST be defined as named constants in a configuration file or config class.
  Inline numeric literals for these values are a violation.
- **No hidden thresholds**: If a threshold value affects a decision, it MUST be visible in
  configuration and documented with its rationale.
- **Model version documentation**: Any AI model used MUST have its version, architecture,
  and source documented in the spec or a `models.md` file.
- **Threshold change documentation**: Any change to a threshold or tuning parameter MUST
  be recorded in the commit message and spec with the rationale and measured impact.
- **Experimental isolation**: Code in `poc/` or `experiments/` directories is explicitly
  untrusted. It MUST NOT be imported by validated or approval-ready modules.
- **Refactoring rules**: When a POC module is promoted to validated status, it MUST be
  refactored to satisfy all module separation and naming rules before promotion is accepted.
  Promotion of structurally non-compliant code is a constitution violation.

---

## § 18 · Documentation Standards

**Rationale**: Undocumented assumptions and limitations are the primary cause of demo
failures and stakeholder confusion.

Every feature spec, plan, and promotion artifact MUST document:

- **Assumptions**: What must be true for the feature to work (e.g., enrollment complete,
  known corridor route, camera placement assumptions).
- **Constraints**: Hard boundaries of the current implementation (e.g., enrolled identities
  only, 2 cameras only, 10 minutes de-duplication window).
- **Controlled-scenario limitations**: What the feature does NOT do in uncontrolled
  conditions (e.g., "does not handle unfamiliar angles or low-light conditions").
- **Architecture decisions**: Which approach was chosen and why alternatives were rejected.
- **Model versions**: Which model variant, weights, and configuration were used.
- **Threshold values**: All configurable thresholds, their current values, and tuning rationale.
- **Camera mappings**: Which cameras are assigned to which feature, with spatial description.
- **DVR assumptions**: Which DVR(s), RTSP URL format, sub-stream resolution.
- **Performance results**: Test results with counts, rates, and conditions.
- **Known failure modes**: Scenarios where the feature is known to fail or degrade.
- **Test evidence**: Link or reference to evidence files.
- **Operator guidance**: How to run the demo, what to expect, what to tell stakeholders.
- **Demo scripts**: Step-by-step scripted demo procedure for approval-phase presentations.
- **Stakeholder approval evidence package**: Assembled in `specs/approval-evidence/`.

All documentation MUST be updated before any promotion gate review.

---

## § 19 · Git / PR / Release Workflow

**Rationale**: Unreviewed code in approval demos and tangled branch histories undermine
confidence in the system's professionalism.

### Branch Strategy

- `main`: Stable, governance-compliant code only. Direct commits prohibited.
- `poc/*`: Exploratory branches. MUST NOT be merged to main without promotion review.
- `feat/*`: Feature implementation branches for validated and approval-ready work.
- `fix/*`: Bug fix branches.

### Experiment Isolation

- All exploratory or redesign work MUST begin in a `poc/*` branch.
- Experimental code MUST NOT be merged to `main` or `feat/*` until it passes the relevant
  promotion gate and completes a promotion review.

### PR Requirements

Every PR targeting `main` or a `feat/*` branch MUST include:

- A description stating which promotion gate the PR satisfies (or which improvement it delivers).
- Evidence attached or linked: test results, metric summaries, or demo run notes.
- Constitution compliance check: which principles are affected and how compliance is maintained.
- Any Complexity Tracking entries for constitution deviations.
- No failing tests, no hardcoded secrets, no unresolved TODO comments in promoted paths.

### Promotion Rules

```
poc/* (exploratory) → validated: passes promotion gate + promotion review
validated          → approval-ready: passes full promotion gate + evidence package
approval-ready     → MVP-ready: formal stakeholder approval received + MVP scope agreed
```

### Definition of Done (Per Feature)

A feature is done when ALL of the following are true:
1. It passes all promotion gate criteria for its phase (§ 16).
2. Documentation per § 18 is complete.
3. No regression in any previously promoted feature.
4. PR reviewed and merged per the PR requirements above.
5. Evidence package assembled.

### Release Discipline

- In the approval phase, there are no "releases" — only demo-ready states.
- A demo-ready state MUST be tagged in git with the date and capability (e.g., `demo/2026-04-12/phase-a`).
- Demo tags MUST be created only from code that has passed the approval gate.

---

## § 20 · Governance and Amendment Process

**Rationale**: Without a defined governance process, scope expansion happens by default and
the constitution becomes meaningless.

### Scope Expansion

- Only the project lead (Mohamed Fouad) or a designated technical authority MAY approve
  scope expansion beyond the current in-scope list (§ 2).
- Scope expansion MUST be documented as an amendment to this constitution (version bump +
  updated § 2 scope boundaries).
- Verbal approval of scope expansion is NOT sufficient — it MUST be committed to the
  constitution before work begins.

### Promotion Approvals

- Promotion from `poc/*` (exploratory) to validated: requires self-review or peer review
  confirming all gate criteria in § 16 are met, with evidence attached.
- Promotion from validated to approval-ready: requires a promotion review confirming all
  gate criteria, evidence package assembled, and documentation complete.
- Promotion from approval-ready to MVP-ready: requires formal stakeholder approval and
  an agreed MVP scope definition.

### Failed Assumption Recording

- When an assumption fails during implementation or testing, it MUST be documented in
  a `failures.md` file in the relevant spec directory within 24 hours.
- Failed assumptions MUST NOT be silently discarded or ignored in future specs.

### Temporary Exception Process

- If a constitution rule cannot be met under deadline pressure, a Temporary Exception MAY
  be requested using the template in Appendix O.
- A Temporary Exception is valid for a maximum of 48 hours in the approval phase.
- All Temporary Exceptions MUST be resolved before the MVP Readiness Promotion Gate.

### Constitution Evolution

| Phase | Change Type Permitted |
|---|---|
| Approval Phase | PATCH only (clarifications). MINOR/MAJOR require lead approval. |
| MVP Phase | MINOR for new module rules. MAJOR for principle redefinition. |
| Scale-Up Phase | Any version bump with lead approval and propagation review. |

### Spec Compliance

Every new feature spec MUST include a "Constitution Compliance" section stating:
- Which phase (Approval, MVP, Scale-Up) the feature belongs to.
- Which principles are directly exercised by the feature.
- Any deviations, with Temporary Exception references if applicable.

---

## Core Principles (Summary Index)

| # | Principle | Priority |
|---|---|---|
| I | Approval-First Delivery | NON-NEGOTIABLE |
| II | Scope Boundary Law | NON-NEGOTIABLE |
| III | POC Recovery and Redesign Law | Mandatory |
| IV | Modular Architecture Law | Mandatory |
| V | Reliability and Evidence Law | Mandatory |

This constitution supersedes all other practices, patterns, conventions, and prior
constitution versions (including v1.0.x) on this project.

All implementation plans (plan.md) MUST include a Constitution Check section and verify
compliance before Phase 0 research begins and again after Phase 1 design.

Any principle violation discovered during implementation MUST be logged in Complexity
Tracking with rationale before proceeding. Undocumented violations are not permitted.

**Version policy**: MAJOR = principle removal or non-backward-compatible redefinition;
MINOR = new principle, section, or material expansion; PATCH = clarification or wording fix.

---

## Appendix A · Assumptions

The following assumptions underpin this constitution and MUST be reviewed when the phase changes:

1. The stakeholder-approval deadline is approximately 3 working days from the date of this
   constitution version (2026-04-09).
2. Professional paired face + full-body images are available for enrolled school staff.
3. At least one DVR RTSP stream is accessible at `<private-ip>` for live camera testing.
4. The primary development hardware has an NVIDIA GPU supporting CUDA 12.7+ and FP16 inference.
5. Only Python-based solutions are in scope for this phase.
6. The school has granted authorization for AI processing of staff biometric data for this
   proof-of-concept, subject to appropriate data handling controls.
7. InsightFace or equivalent face recognition library is available and installable.
8. The demo will be conducted in a controlled environment with enrolled participants.

---

## Appendix B · Current Phase Summary

**Phase**: Stakeholder-Approval Phase
**Deadline**: ~3 working days from 2026-04-09
**Primary objective**: Demonstrate credibility, not completeness
**Active capability**: Phase A — Face recognition attendance (CURRENT)
**Next capability**: Phase B — Multi-camera person follow-up (after Phase A passes gate)
**Deferred capability**: Phase C — Smart person search (after Phase B passes gate)
**Known failing POC**: POC 2 (multi-camera tracking) — requires redesign before promotion

---

## Appendix C · Scope Boundary Summary

| Item | Current Phase | MVP Phase | Post-MVP |
|---|---|---|---|
| Face attendance (1–3 cameras) | IN SCOPE | Expanded | Full campus |
| Multi-camera tracking (2–3 cameras) | IN SCOPE | Expanded | Campus-wide |
| Smart person search | Phase C (after A+B) | Full | — |
| Web dashboard | OUT | IN SCOPE | — |
| Anomaly detection | OUT | OUT | Possible |
| Weapon/LPR detection | OUT | OUT | OUT |
| Crowd analytics/heatmaps | OUT | OUT | Possible |
| 256-camera coverage | OUT | OUT | IN SCOPE |

---

## Appendix D · Approval-Ready Capability Definition

A capability is approval-ready if it satisfies ALL of:

1. Solves a visible, real operational problem.
2. Works repeatably in a controlled, defined scenario (≥ 3 consecutive successful runs).
3. Produces visible, stakeholder-legible output (log, visualization, result list).
4. Handles uncertainty honestly (low-confidence results flagged, not hidden).
5. Performance stated with a measured number, not a verbal assertion.
6. Assumptions and limitations documented and ready to present.
7. Not merely a technical experiment — must answer "what does this mean for the school?"

---

## Appendix E · Recommended Approval-Phase Feature Set

Priority 1 (required for approval):
- Face recognition attendance for N enrolled staff on 1–2 entry cameras.
- Attendance log with identity, confidence, timestamp, camera.
- Known-person side-by-side demo: reference image vs. live detection.

Priority 2 (strongly recommended for approval):
- Cross-camera person follow-up on 2 cameras (known corridor).
- Tracked journey visualization.
- Confidence scores and handoff evidence visible.

Priority 3 (include only if Phase A and B are fully passing):
- Person search by face or appearance on a 2-camera subset.
- Ranked result list with confidence scores.

Do NOT include in the approval demo:
- Any feature not passing its gate.
- Any feature that requires a disclaimer longer than one sentence.

---

## Appendix F · Smart Data Usage Recommendations

To maximize demo strength using available professional images:

| Strategy | Recommended Use | Assumption to Disclose |
|---|---|---|
| Side-by-side reference | Show enrollment photo next to CCTV detection for immediate visual confirmation | Professional photo vs. CCTV quality gap |
| Known-route walk-through | Enroll 3–5 staff; walk through 2-camera corridor; show matched journey | Controlled scenario; real-world accuracy will differ |
| Gallery completeness demo | Attempt to recognize a non-enrolled person; show "unknown" result | Demonstrates false-acceptance protection |
| Appearance baseline | Extract clothing attributes from full-body images; use as search index | Images taken in controlled lighting — CCTV conditions differ |
| Confidence distribution | Show a histogram of confidence scores across 10–15 recognition events | Shows threshold reasoning to stakeholders |

---

## Appendix G · POC 1 Recovery and Success Criteria Template

**Feature**: Face Recognition / Attendance — Single Camera
**Current status**: [COMPLETE / INCOMPLETE / REDESIGNING]
**Branch**: poc1 / feat/attendance

### Success Criteria (ALL must be met)

- [ ] Face detection and recognition pipeline running on live RTSP stream.
- [ ] InsightFace or equivalent model loaded; embedding gallery built from enrollment images.
- [ ] Recognition accuracy ≥ 90% on enrolled identities in controlled test (N ≥ 10 runs).
- [ ] False acceptance rate ≤ 5% on non-enrolled faces (N ≥ 5 non-enrolled subjects tested).
- [ ] Attendance log produced: identity, confidence, timestamp, camera ID, frame reference.
- [ ] Duplicate suppression confirmed: same identity does not repeat within 10-minute window.
- [ ] Unknown faces logged, not discarded.
- [ ] All thresholds externalized to configuration file.
- [ ] No hardcoded secrets or paths.
- [ ] Demo run 3 consecutive times without failure.
- [ ] Assumptions and limitations documented in spec.

### Evidence Required

- Test result log (accuracy, FAR counts, run timestamps).
- Demo video or annotated screenshot sequence.
- Configuration file reviewed and documented.

---

## Appendix H · POC 2 Recovery and Success Criteria Template

**Feature**: Multi-Camera Person Follow-Up — 2 Cameras, Known Corridor
**Current status**: INSUFFICIENT — redesign required
**Branch**: poc2 / feat/tracking

### Pre-Redesign Requirements

- [ ] Failures from current POC 2 documented in `specs/003-enhance-detection/failures.md`.
- [ ] Root cause of poor accuracy identified (appearance-only re-ID failure, camera FOV mismatch,
  parameter tuning failure, etc.) and documented.
- [ ] Redesign approach selected and documented (e.g., zone handoff model, appearance + time window,
  reduced camera count, constrained corridor only).

### Success Criteria (ALL must be met after redesign)

- [ ] Camera pair selected based on actual testing, spatial relationship documented.
- [ ] Correct continuity rate ≥ 80% on defined test route (N ≥ 10 journey tests).
- [ ] False continuity rate ≤ 10% on defined test route (documented).
- [ ] Handoff confidence scores visible in demo output.
- [ ] At least one rejected false-link demonstrated.
- [ ] Re-ID threshold and transit window externalized to configuration.
- [ ] Phase A (face attendance) still functional — regression test passes.
- [ ] Demo run 3 consecutive times without failure.
- [ ] Assumptions and limitations documented in spec.

### Evidence Required

- Test result log (correct continuity count, false continuity count, conditions).
- Failures.md documenting prior POC 2 approach failures.
- Demo video or annotated visualization of tracked journey.

---

## Appendix I · Phase C Smart Person Search Success Criteria Template

**Feature**: Smart Person Search by Face / Appearance
**Prerequisite**: Phase A AND Phase B both passing their gates.
**Branch**: feat/person-search

### Success Criteria (ALL must be met)

- [ ] Phase A passing all gate criteria (documented, no regression).
- [ ] Phase B passing all gate criteria (documented, no regression).
- [ ] Search accepts at minimum: face image query, full-body image query.
- [ ] Top-3 recall ≥ 75% on enrolled profiles across defined query types (N ≥ 15 queries).
- [ ] Results ranked by confidence score, source camera shown.
- [ ] Results below configured minimum score excluded or flagged.
- [ ] Camera subset and time range searched stated in result output.
- [ ] Search module architecturally separate from attendance and tracking modules.
- [ ] Demo run 3 consecutive times without failure.

### Evidence Required

- Test result log (top-3 recall rate, query types tested, conditions).
- Demo video or annotated result screenshots.

---

## Appendix J · Stakeholder Approval Checklist

Before requesting stakeholder approval, ALL of the following MUST be checked:

- [ ] At minimum, Phase A (face attendance) is fully passing its gate (Appendix G).
- [ ] Every presented capability has been demo-run ≥ 3 consecutive successful times.
- [ ] All limitations and assumptions are documented and ready to present.
- [ ] Evidence package assembled in `specs/approval-evidence/`:
  - Performance logs (accuracy rates, false match rates, latency).
  - Demo video or screenshot sequence.
  - Assumptions document.
  - Architecture overview (one diagram or description).
  - Honest roadmap (approval → MVP → scale).
- [ ] No capability presented that has not passed its gate.
- [ ] Demo script tested and rehearsed.
- [ ] "Unknown / uncertain" examples included in demo (not hidden).
- [ ] Hardware and camera setup confirmed and ready.
- [ ] No exaggerated claims. Every stated figure is backed by evidence.

---

## Appendix K · MVP Readiness Promotion Checklist

Before moving from approval demos to MVP hardening:

- [ ] Formal stakeholder approval received and documented.
- [ ] MVP scope formally agreed (which features, which cameras, which users).
- [ ] All approval-phase POCs promoted to validated status (gates passed).
- [ ] Architecture review: module separation compliant with § 8.
- [ ] Security review: no hardcoded secrets, biometric data access-controlled.
- [ ] Documentation complete per § 18 for all promoted features.
- [ ] Regression test suite established for all promoted features.
- [ ] Configuration schema defined for camera/DVR onboarding (§ 12).
- [ ] Scope boundary updated in § 2 for MVP phase.
- [ ] Constitution version bumped to reflect MVP phase transition.

---

## Appendix L · Definition of Done Template

**Feature**: [FEATURE NAME]
**Phase**: [Approval / MVP / Scale-Up]
**Promotion gate**: [Appendix G / H / I]

Done criteria (ALL must be checked):

- [ ] All promotion gate criteria passed (evidence attached).
- [ ] Documentation complete per § 18.
- [ ] No regression in any previously promoted feature (tested).
- [ ] PR reviewed per § 19 requirements.
- [ ] Evidence package assembled and linked in PR.
- [ ] No hardcoded secrets, paths, or thresholds in promoted code.
- [ ] Configuration file updated and documented.
- [ ] Demo script updated to include this feature.
- [ ] Any Temporary Exceptions resolved or renewed with justification.

---

## Appendix M · PR Compliance Checklist

Every PR targeting `main` or a `feat/*` branch MUST answer YES to ALL:

- [ ] Which promotion gate does this PR satisfy, or which improvement does it deliver?
- [ ] Is evidence attached or linked (test results, metrics, demo notes)?
- [ ] Is the Constitution Check section in plan.md updated and passing?
- [ ] Are all new thresholds externalized to configuration?
- [ ] Is there no hardcoded secret, credential, or path?
- [ ] Is experimental code in `poc/` or `experiments/` directory only?
- [ ] Are all module boundaries respected (§ 8)?
- [ ] Is there no regression in previously promoted features?
- [ ] Is documentation updated per § 18?
- [ ] Are all Complexity Tracking entries written for any constitution deviations?

---

## Appendix N · Spec Compliance Review Checklist

Every new feature spec MUST include:

- [ ] "Constitution Compliance" section stating phase and applicable principles.
- [ ] "Scope Evaluation" section: answers to the 3 gate questions in § 2.
- [ ] "Assumptions" section per § 18.
- [ ] "Constraints / Controlled-Scenario Limitations" section per § 18.
- [ ] "Acceptance Criteria" with measurable thresholds, not vague descriptors.
- [ ] "Known Failure Modes" section.
- [ ] "Data Usage" section if biometric data is involved (§ 7 and § 13).
- [ ] Promotion gate reference (which appendix applies).
- [ ] No scope elements from the "Out of Scope" list in § 2 unless Temporary Exception granted.

---

## Appendix O · Amendment / Exception Template

### For Constitution Amendments

```
Amendment Request
=================
Date: YYYY-MM-DD
Requested by: [Name]
Section(s) affected: [§ X, § Y]
Type of change: MAJOR / MINOR / PATCH
Description of change: [Clear description]
Rationale: [Why is this change needed?]
Impact on existing work: [What needs to be updated?]
Propagation review: [Which templates and specs need updating?]
Approval: [Lead sign-off]
New version: [X.Y.Z]
```

### For Temporary Exceptions

```
Temporary Exception Request
===========================
Date: YYYY-MM-DD
Requested by: [Name]
Rule violated: [§ X, specific rule]
Duration: [Maximum 48 hours in approval phase]
Reason: [Specific deadline or constraint forcing the exception]
Mitigation: [How the risk is being managed during the exception period]
Resolution plan: [What will be done to comply after the exception expires]
Approval: [Lead acknowledgment]
Expiry date: YYYY-MM-DD
Status: [ACTIVE / RESOLVED / EXPIRED]
```
