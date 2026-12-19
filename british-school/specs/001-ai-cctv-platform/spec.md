# Feature Specification: Smart Campus AI CCTV Platform

**Feature Branch**: `001-ai-cctv-platform`
**Created**: 2026-03-09
**Status**: Draft

---

## User Scenarios & Testing *(mandatory)*

### User Story 1 — Real-Time Threat Detection and Alerting (Priority: P1)

A security operator on duty monitors the campus through a dashboard. When a behavioral rule is violated — a person in a restricted zone, a fight detected, or an intruder after hours — the operator receives a real-time alert with a snapshot, camera location, event type, and severity level. The operator acknowledges the alert and responds.

**Why this priority**: This is the primary operational value of the platform. Without reliable alerting, the system delivers no safety benefit. All other features exist to support or refine this core loop.

**Independent Test**: Can be tested by simulating a rule violation on a single camera and verifying an alert is raised on the dashboard with correct metadata within 5 seconds. Delivers immediate security value.

**Acceptance Scenarios**:

1. **Given** a camera is configured with a restricted zone and an after-hours schedule, **When** a person enters the zone outside permitted hours, **Then** an alert appears on the operator dashboard within 5 seconds with a snapshot, camera name, zone name, event type, severity, and timestamp.

2. **Given** the operator dashboard is open, **When** multiple simultaneous alerts are triggered on different cameras, **Then** alerts are displayed in severity order, deduplication suppresses repeated triggers from the same event within the configured window, and each alert remains individually actionable.

3. **Given** an active alert, **When** the operator acknowledges it, **Then** the alert is marked as acknowledged with the operator identity and timestamp, and it is removed from the active queue.

---

### User Story 2 — Zone and Rule Configuration by Security Administrator (Priority: P1)

A security administrator needs to configure detection zones on cameras, assign behavioral rules to each zone, and set time-based schedules without involving IT. They define a polygon on a camera view, assign an intrusion rule, and set it to trigger only after 17:00. Changes take effect on the next monitoring cycle.

**Why this priority**: Without the ability to configure zones and rules, the system cannot distinguish between permitted and unpermitted activity. This is a prerequisite for accurate alerting.

**Independent Test**: Can be tested by drawing a zone on a single camera, assigning an intrusion rule with a specific schedule, and verifying alerts are generated correctly during the active window and not outside it.

**Acceptance Scenarios**:

1. **Given** a camera is registered in the system, **When** an administrator draws a detection zone polygon on the camera view and assigns an intrusion rule with a time schedule, **Then** the zone is saved, visible in the camera view overlay, and the rule becomes active during the configured hours.

2. **Given** a configured zone exists, **When** the administrator modifies the zone polygon or changes the schedule, **Then** the update takes effect within one monitoring cycle without requiring a system restart.

3. **Given** a rule is configured with a time-based schedule, **When** a detection occurs inside the zone outside the active hours, **Then** no alert is generated.

---

### User Story 3 — People Counting and Crowd Analytics for Campus Management (Priority: P2)

Campus management reviews daily people-counting reports and real-time crowd density indicators at key entrances and common areas. They use this data to manage peak-hour access, identify unusual crowd buildups, and generate occupancy reports.

**Why this priority**: Delivers measurable operational value beyond security — supports campus management decisions. Important but not a safety-critical baseline.

**Independent Test**: Can be tested on a single entrance camera by verifying the crossing counter increments when a person passes the counting line, and that a density alert is raised when the headcount in a zone exceeds a configured threshold.

**Acceptance Scenarios**:

1. **Given** an entrance camera is configured with a crossing line, **When** a person crosses the line, **Then** the entry count for that camera increments in real time on the dashboard.

2. **Given** a zone is configured with a crowd density threshold, **When** the number of people detected in the zone exceeds the threshold, **Then** a crowd density alert is raised with current headcount and camera reference.

3. **Given** a school day is complete, **When** campus management opens the analytics report, **Then** they see per-entrance entry and exit totals, peak-hour breakdowns, and a daily summary for the selected date.

---

### User Story 4 — Post-Incident Person Search and Tracking (Priority: P2)

Following an incident, a security investigator needs to locate a person of interest across the campus. They provide a reference image or track ID from one camera, and the system searches historical footage across all cameras for appearances of the same individual, building a timeline of their movements.

**Why this priority**: Directly supports post-incident investigations that would otherwise require hours of manual footage review. High operational value but used reactively, not continuously.

**Independent Test**: Can be tested by submitting a known person's reference image and verifying that the system returns a timestamped list of camera appearances matching that individual.

**Acceptance Scenarios**:

1. **Given** a track ID or reference image is provided, **When** the investigator submits a search, **Then** the system returns a chronological list of camera appearances with timestamps, snapshots, and camera identifiers for that individual.

2. **Given** multiple cameras observed the same person, **When** the timeline is displayed, **Then** the appearances are ordered by time and linked so the investigator can play the relevant clip from each camera.

3. **Given** no matching appearances exist in the search window, **When** the search completes, **Then** the system returns an empty result with a clear indication that no matches were found.

---

### User Story 5 — Face Recognition at Designated Entrances (Priority: P2)

At key entrance cameras, the system compares detected faces against a pre-enrolled database of staff and students. When an unrecognized face is detected at an entrance, or when a recognized individual is flagged, a notification is raised for the security operator.

**Why this priority**: High-value feature for access monitoring, but restricted to specific cameras and dependent on a maintained face database. Not required for baseline security operations.

**Independent Test**: Can be tested on a single entrance camera by verifying that an enrolled face is recognized and logged, and that an unknown face generates a notification.

**Acceptance Scenarios**:

1. **Given** a face database is enrolled and a designated entrance camera is active, **When** a person faces the camera within the detection range, **Then** the system attempts a face match and logs the result (matched identity, confidence score, or "unknown").

2. **Given** an unknown face is detected at an entrance, **When** the confidence score falls below the recognition threshold, **Then** a notification is raised with a snapshot for the operator to review manually.

3. **Given** low-light conditions at an entrance, **When** the IR illuminator is active, **Then** the face detection success rate is maintained within acceptable bounds for the conditions.

---

### User Story 6 — System Health Monitoring for IT Administrator (Priority: P3)

An IT administrator monitors the health of all camera streams, the AI pipeline, GPU utilization, storage consumption, and service status from a single operations dashboard. When a stream drops or storage exceeds a threshold, they are notified automatically.

**Why this priority**: Critical for long-term reliability but does not directly generate safety alerts. Supports the platform without being user-facing security functionality.

**Independent Test**: Can be tested by deliberately disconnecting a DVR from the network and verifying that the stream health dashboard reflects the outage within 60 seconds, and that a system health alert is generated.

**Acceptance Scenarios**:

1. **Given** all services are running, **When** the IT administrator opens the health dashboard, **Then** they see per-stream status, GPU utilization, inference latency, storage utilization, and service uptime for all system components.

2. **Given** a camera stream is lost, **When** the system detects the disconnection, **Then** it attempts automatic reconnection and flags the stream as degraded on the health dashboard, with a notification to the IT administrator.

3. **Given** storage utilization exceeds 80% of capacity, **When** the threshold is breached, **Then** the IT administrator receives an alert with current usage and projected time to full capacity.

---

### Edge Cases

- What happens when a DVR goes offline mid-recording — does the AI server retain partial tracking state?
- How does the system handle a person who stays within an authorized zone but remains motionless for 30+ seconds in a location where motionless detection is active?
- How does the rules engine behave if a zone rule configuration change is applied while an active tracking event for that zone is in progress?
- What happens when the face database is unavailable — does the system degrade gracefully to detection-only mode at entrance cameras?
- How does the event system handle a burst of simultaneous alerts from multiple cameras during a mass-movement event (e.g., school bell)?
- What happens when storage reaches 100% capacity — does the system apply retention policy automatically or pause recording?
- How does the system behave when two persons in a dense crowd are assigned the same track ID erroneously?
- What happens if the AI server reboots — do DVRs continue recording, and does the AI server resume processing all streams on restart without manual intervention?

---

## Clarifications

### Session 2026-03-09

- Q: What is the regulatory compliance posture for collecting and processing biometric (face recognition) data on school students? → A: Treat as internal security tool only — no external regulatory framework applied, school's own policy governs.
- Q: How should role permissions be structured across the platform? → A: Two-tier: Administrators have full access; Operators/Investigators have read + alert-response only; IT Admins have health dashboard only.
- Q: Beyond "acknowledged", what additional alert states should the system support? → A: Two states only — Triggered → Acknowledged. Operator takes appropriate action independently outside the system.
- Q: Should the dashboard be accessible from outside the school network? → A: LAN-only — dashboard accessible only from within the school network.
- Q: Should analytics reports be exportable outside the dashboard? → A: Dashboard view only — no export. Export deferred to a future phase.

### Session 2026-03-09 (POC Scope)

- Q: What should the POC visually show the stakeholder? → A: Simple web page showing live camera grid with count numbers overlaid per camera.
- Q: Which counting features should the POC demonstrate? → A: Both entry/exit line crossing counts and live zone headcount (people present inside a polygon).

---

## Requirements *(mandatory)*

### Functional Requirements

**Stream Ingestion**

- **FR-001**: System MUST continuously ingest live RTSP streams from all registered DVR channels.
- **FR-002**: System MUST automatically reconnect to any dropped RTSP stream without operator intervention, within a configurable timeout period.
- **FR-003**: System MUST process sub-streams (reduced resolution) for AI inference and leave main stream recording to DVRs unaffected.
- **FR-004**: System MUST monitor the health of every stream and surface per-stream status (active, degraded, offline) in the operations dashboard.

**Detection and Tracking**

- **FR-005**: System MUST detect persons and vehicles in real time across all active camera streams.
- **FR-006**: System MUST assign and maintain consistent tracking IDs to detected individuals across consecutive frames within a single camera view.
- **FR-007**: System MUST count persons crossing designated entry/exit lines at configured cameras.
- **FR-008**: System MUST monitor the position of tracked persons within configured zone polygons to evaluate rule conditions.
- **FR-009**: System MUST detect vehicles and compare them against a configurable authorized vehicle whitelist.
- **FR-010**: System MUST detect persons who remain motionless beyond a configurable time threshold in zones where this rule is active.
- **FR-011**: System MUST detect fight and physical altercation events using multi-frame behavioral analysis, requiring sustained confirmation before raising an alert.

**Advanced Analytics (Selective)**

- **FR-012**: System MUST perform face detection and recognition at designated entrance cameras against an enrolled face database.
- **FR-013**: System MUST support post-incident person re-identification by accepting a reference image or track ID and returning matching appearances across historical footage.
- **FR-014**: System MUST assess crowd density in configured zones and raise alerts when density thresholds are exceeded.

**Rules and Event Logic**

- **FR-015**: System MUST support time-based schedules for all zone rules, allowing rules to be active only during specified hours and days.
- **FR-016**: System MUST apply location masking to suppress rule triggers in specified areas (e.g., fight detection disabled in sports areas).
- **FR-017**: System MUST deduplicate alerts from the same event source within a configurable suppression window to prevent alert flooding.
- **FR-018**: System MUST apply configurable confirmation windows (minimum sustained duration) before raising behavioral alerts such as loitering or motionless detection.
- **FR-019**: System MUST apply a minimum bounding box size filter on after-hours person detection to suppress false positives from animals.
- **FR-020**: System MUST assign severity levels to alerts based on rule configuration and event type.

**Access Control**

- **FR-037**: System MUST enforce role-based access with two permission tiers: Administrator (full access) and Operator/Investigator (read + alert-response only).
- **FR-038**: IT Administrator role MUST be restricted to the health and observability dashboard — no access to alert management, camera configuration, or footage.
- **FR-039**: Zone configuration, rule management, camera registration, face enrollment, and vehicle whitelist management MUST be restricted to Administrator role only.
- **FR-040**: Operators MUST be able to view live alerts, acknowledge alerts, view camera streams, and access the people-counting dashboard — but not modify any configuration.
- **FR-041**: Investigators MUST be able to submit and view post-incident person search results — but not acknowledge live alerts or modify any configuration.

**Configuration and Management**

- **FR-021**: System MUST allow administrators to register cameras with metadata including location, DVR assignment, and physical area.
- **FR-022**: System MUST allow administrators to draw zone polygons on camera views and assign behavioral rules to each zone.
- **FR-023**: System MUST allow administrators to configure alert thresholds, confirmation windows, suppression durations, and schedules per rule.
- **FR-024**: System MUST allow administrators to maintain an authorized vehicle whitelist with associated access time windows.
- **FR-025**: System MUST allow administrators to enroll, update, and remove faces from the recognition database.
- **FR-026**: System MUST store all configuration changes with timestamp and actor identity for audit purposes.

**Storage and Retention**

- **FR-027**: System MUST store detection events with camera reference, timestamp, type, confidence score, and bounding box.
- **FR-028**: System MUST store alert records with severity, event reference, snapshot, acknowledgement status, and operator identity.
- **FR-029**: System MUST store video clips of triggered events for a configurable retention period (default: 30 days).
- **FR-030**: System MUST automatically enforce retention policies, purging data beyond the retention window to prevent storage overflow.
- **FR-031**: System MUST store per-camera stream health history for operational review and trending.

**Monitoring and Observability**

- **FR-032**: System MUST expose real-time metrics for GPU utilization, inference latency, dropped frames, and event throughput.
- **FR-033**: System MUST expose per-service health status and generate alerts when a service becomes unavailable.
- **FR-034**: System MUST track and display storage utilization with alerts when approaching capacity thresholds.

**Resilience**

- **FR-035**: System MUST operate independently of DVR recording — loss of the AI server MUST NOT affect DVR recording in any way.
- **FR-036**: System MUST resume processing all camera streams automatically upon restart, without manual reconfiguration.

---

### Key Entities

- **Camera**: Unique identifier, assigned DVR and channel, physical location label, area classification, assigned zones, stream status, IR illuminator flag.
- **DVR**: IP address (no credentials stored in spec), channel count, network status, last seen timestamp.
- **Zone**: Polygon coordinates (relative to camera frame), assigned camera, zone type, list of active rules, associated schedule.
- **Rule**: Rule type (intrusion, loitering, motionless, fight, crowd density, vehicle, after-hours), associated zone, threshold parameters, confirmation window, suppression window, schedule, location mask flags.
- **Detection Event**: Camera reference, timestamp, event type, object class (person/vehicle/face), bounding box, track ID, confidence score.
- **Track**: Persistent identity assigned to a detected individual; links detection events across frames; carries Re-ID feature vector.
- **Alert**: Severity level, event type, camera reference, zone reference, snapshot path, clip path, triggered timestamp, acknowledgement status, acknowledging operator, acknowledgement timestamp.
- **Face Record**: Enrolled identity name/ID, face embedding vector, enrollment date, active/inactive status.
- **Vehicle Record**: Identifier (plate or description), whitelist status, authorized access time windows.
- **System Health Record**: Timestamp, stream status per camera, GPU utilization, inference latency percentiles, dropped frame count, service availability flags, storage utilization.
- **Audit Log Entry**: Timestamp, actor identity, action type, affected entity, change summary.
- **User Account**: Username, assigned role (Administrator / Operator / Investigator / IT Administrator), active/inactive status, last login timestamp.

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: All 208 camera streams are processed continuously in real time with alert latency no greater than 5 seconds from event trigger to dashboard notification.
- **SC-002**: The system automatically recovers from individual stream failures within 30 seconds of disconnection, without operator intervention.
- **SC-003**: The AI server going offline does not interrupt or degrade DVR recording on any of the 208 cameras — verified by DVR recording continuity during a planned AI server restart.
- **SC-004**: Security operators respond to at least 80% of raised alerts as actionable, indicating the false alert rate is low enough not to cause alert fatigue.
- **SC-005**: The system operates continuously 24/7 with no more than 4 hours of unplanned downtime per year.
- **SC-006**: All 10 detection features are fully operational across the complete campus within 8 weeks of hardware installation.
- **SC-007**: A security administrator can configure a new zone with an assigned rule and schedule in under 10 minutes, without IT involvement.
- **SC-008**: Post-incident person search across 30 days of footage completes within 5 minutes of query submission.
- **SC-009**: Event clips and detection data are retained for a minimum of 30 days without manual storage management.
- **SC-010**: Storage utilization remains within capacity under normal operating conditions with automatic retention policy enforcement.
- **SC-011**: GPU utilization remains below 85% under full 208-camera load with all baseline detection features active, leaving headroom for triggered advanced analytics.
- **SC-012**: Face recognition at entrance cameras achieves a match accuracy that produces fewer than 5 false rejections per 100 recognized individuals under normal lighting conditions with IR illuminators active.

---

## Assumptions

- DVR RTSP streams are accessible from the AI server over the existing LAN with stable IP addressing for all 13 DVRs.
- Sub-stream availability (480p) is confirmed on all DVRs — AI inference uses sub-streams exclusively, not main recording streams.
- The existing server room has adequate power, cooling, and rack space for the AI compute server.
- DVR recording continues regardless of AI server state — the AI server is a read-only RTSP consumer.
- The face recognition database will be managed manually by authorized administrators — automated face enrollment is out of scope.
- Face recognition data (embeddings, match logs) is governed exclusively by the school's internal security policy — no external regulatory framework (e.g., GDPR, biometric law) is applied. The school assumes full responsibility for its own data governance.
- Vehicle recognition relies on description/manual whitelist entry, not automatic license plate reading (ANPR), unless specified separately.
- Fight detection and face recognition are run as triggered secondary inference, not as always-on per-camera processing.
- Post-incident Re-ID is a manual investigation tool — it does not run continuously or generate automated real-time alerts.
- Alert delivery is via the dashboard UI with optional webhook/email notification — mobile push notification is treated as a future enhancement.
- Retention policy defaults to 30 days for event clips and 90 days for detection metadata and alert records.
- All software components are open-source or license-free — no commercial AI or video management software licenses are required.
- The dashboard and all platform interfaces are accessible only from within the school LAN — no remote or internet access is in scope for this deployment.

### Phase 0 — Stakeholder POC (pre-production milestone)

A proof-of-concept demo is required before full production planning proceeds. The POC scope is:
- **Environment**: Developer's local PC, connected to the school LAN.
- **DVR scope**: Single DVR (1 of 13), all channels active.
- **Features demonstrated**: (1) Entry/exit line crossing counts — virtual line per camera with in/out counter. (2) Live zone headcount — number of people present inside a drawn polygon per camera.
- **Output**: Simple browser-based web page showing a live camera grid with count overlays updating in real time.
- **Purpose**: Stakeholder demonstration of practical AI counting on real school cameras, to validate the proposal before committing to full hardware procurement.
- **POC success criterion**: Stakeholder can view all channels of the target DVR on one page, see person counts updating live, and confirm the concept is viable.
