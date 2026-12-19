# Feature Specification: Simple Multi-Camera Person Tracking (GUI)

**Feature Branch**: `005-simple-tracker-gui`
**Created**: 2026-04-23
**Status**: Draft
**Input**: User description: "Make it simpler. poc2 already works — use it as the reference. One folder for this feature. One simple GUI for configuration and run. High reliability, no glitches. Proposal-quality."

---

## Summary

A single-purpose tool that lets a demo operator pick a person and watch them get tracked live across a small set of cameras in one window. Everything — cameras, enrolled persons, live view, start/stop — is driven from one GUI. No YAML editing, no CLI, no roles, no audit log, no PDF. The point is a reliable, believable demo suitable for stakeholder approval: press a button, it works; press another, it stops cleanly.

This feature replaces the 004 CLI-first implementation with a simpler, GUI-first one. The 004 functionality stays on its own branch as a historical artifact; this feature is its own self-contained folder.

## User Scenarios & Testing *(mandatory)*

### User Story 1 — Track a chosen person across cameras, live (Priority: P1)

An operator opens the app, picks an enrolled person (or loads a reference photo), clicks Start, and sees the live view with all configured cameras side-by-side. When that person appears on any camera, they are highlighted in red with a confidence readout. When they leave one camera and appear on another, the highlight follows them to the new camera. The operator clicks Stop to end the session.

**Why this priority**: This is the demo. Nothing else in the feature has value without this working reliably.

**Independent Test**: With two cameras configured and one person enrolled, clicking Start shows both feeds; when the enrolled person walks in front of either camera, they are boxed in red with a confidence number; when they move to the other camera, the red box moves to the other feed. Clicking Stop closes the session and shows a summary.

**Acceptance Scenarios**:

1. **Given** two reachable cameras and one enrolled person, **When** the operator picks that person and clicks Start, **Then** within 10 seconds the live view shows both camera feeds and, when the person is visible, a red box + confidence label on the correct feed.
2. **Given** a running session with the target on Camera A, **When** the person walks out of Camera A and into Camera B, **Then** the red highlight appears on Camera B within 3 seconds of them entering its field of view.
3. **Given** a running session, **When** the operator clicks Stop, **Then** the live view closes within 2 seconds and a summary shows duration, target name, and which cameras the target was seen on.
4. **Given** a running session with no target set, **When** people are in view, **Then** each detected person gets a generic per-person box (no red highlight), so the operator can verify detection is working.
5. **Given** a running session, **When** the operator clicks a visible person in the live view, **Then** that person becomes the target and gets the red highlight — without stopping the session.

---

### User Story 2 — Configure cameras in the GUI (Priority: P2)

The operator opens the Cameras panel, adds a camera by selecting a type (local webcam or IP camera) and providing the value (device index or RTSP URL), names it, and clicks Test. If the camera is reachable, it is saved and appears in the Start panel's camera list. If unreachable, the operator sees a clear error message and nothing is saved.

**Why this priority**: Without this, the operator has to edit config files by hand — which is exactly what the operator asked us to eliminate.

**Independent Test**: Adding a camera via the GUI produces a usable camera on the Start panel without any text-editor intervention. Removing a camera from the GUI removes it from the Start panel.

**Acceptance Scenarios**:

1. **Given** the Cameras panel is open, **When** the operator enters a valid RTSP URL and clicks Test, **Then** a "reachable" confirmation appears within 5 seconds.
2. **Given** an invalid RTSP URL, **When** the operator clicks Test, **Then** a clear "unreachable" message appears and Save is disabled.
3. **Given** a saved camera, **When** the operator clicks Remove, **Then** the camera disappears from both the Cameras panel and the Start panel.
4. **Given** camera configuration changes, **When** the app is closed and reopened, **Then** the cameras are still there.

---

### User Story 3 — Enroll a person in the GUI (Priority: P2)

The operator opens the Persons panel, clicks Add, picks one or more reference image files, types a name, and clicks Save. The system extracts the appearance features from the images and stores the person. If an image has no detectable person, the operator sees a clear rejection and can choose a different image.

**Why this priority**: Needed for the primary user story. Could be lower priority if we accepted "click-to-target only" — but enrollment lets the operator rehearse the demo with a known person before stakeholders arrive.

**Independent Test**: Enrolling a person via the GUI then selecting them as the target on the Start panel produces the same behavior as User Story 1.

**Acceptance Scenarios**:

1. **Given** the Persons panel is open, **When** the operator picks a clear photo and names the person, **Then** the person appears in the target-selection list within 5 seconds.
2. **Given** a photo with no visible person, **When** the operator tries to enroll, **Then** the system shows "no person detected in image" and does not save.
3. **Given** a saved person, **When** the operator clicks Remove, **Then** the person disappears from the target-selection list.
4. **Given** enrolled persons, **When** the app is closed and reopened, **Then** those persons are still there.

---

### User Story 4 — Load a one-shot target from image (Priority: P3)

During a demo the operator is handed a photo of someone who was never pre-enrolled (e.g. "please find this visitor"). They pick "Target from image…", choose the file, and click Start. The system treats that image as the target for this session only — it is not saved to the enrolled persons list.

**Why this priority**: Nice-to-have for realism. The core flow (P1) is already covered by either enrolled persons (P2) or click-to-target mid-session.

**Independent Test**: Starting with a temporary image target works exactly like starting with an enrolled target, but the person does not appear on the enrolled-persons list afterward.

**Acceptance Scenarios**:

1. **Given** a photo file, **When** the operator picks it as a one-shot target and clicks Start, **Then** the session runs with that photo as the target and the photo is not added to enrolled persons.
2. **Given** a photo with no detectable person, **When** the operator picks it as a one-shot target, **Then** the system shows a clear rejection before Start is enabled.

---

### Edge Cases

- **No cameras configured**: Start button is disabled with a tooltip explaining why.
- **No target set at Start**: Session runs in "detect everyone" mode. Operator can pick a target mid-session by clicking a person in the live view.
- **RTSP stream drops mid-session**: The affected camera's tile shows a "reconnecting…" overlay; the other cameras keep running; the system reconnects automatically and the tile resumes live within 10 seconds of the stream being available again.
- **Reference image has multiple people**: The system uses the largest detected person as the target (consistent with the working poc2 behavior).
- **Two people look similar**: The system does not confirm the target unless the top candidate scores meaningfully higher than the second-best candidate (margin-based matching). If the margin is too small, no red highlight is drawn this frame.
- **Target not visible on any camera**: No red highlight. Generic per-person boxes still appear on other detections. No error — this is normal.
- **Operator clicks Start twice**: The second click is a no-op. Only one session runs at a time.
- **Operator closes the window while a session is running**: The session shuts down cleanly (readers stopped, window destroyed) and the process exits within 3 seconds.
- **GPU not available**: The app starts, shows a clear "GPU required" message, and disables Start. Configuration and enrollment still work (for prep on a different machine).

---

## Requirements *(mandatory)*

### Functional Requirements

**GUI shell**

- **FR-001**: The system MUST present a single application window with three areas visible without tab-switching: Cameras list, Persons list, and Start/Stop controls with target selection.
- **FR-002**: The system MUST run from a single launch command (one entry point). No separate CLI is required for the demo flow.
- **FR-003**: The GUI MUST remain responsive (no UI freeze longer than 200 ms) while a tracking session is running.
- **FR-004**: The system MUST handle one tracking session at a time. Clicking Start while a session is already running MUST be a no-op.
- **FR-005**: Closing the application window while a session is running MUST stop the session cleanly within 3 seconds (no orphaned processes, no zombie camera readers).

**Live view**

- **FR-010**: When Start is clicked, the live view MUST show all selected cameras side-by-side in one frame.
- **FR-011**: When a target is set, the target MUST be drawn with a red box and a confidence readout on the camera where they are currently visible.
- **FR-012**: When no target is set, every detected person MUST receive a generic per-person box (not red) so the operator can confirm detection is working.
- **FR-013**: Bounding boxes MUST reflect the current frame only — no stale overlays from prior frames, no ghost boxes.
- **FR-014**: Each camera tile MUST display its name and current status (live / reconnecting / disconnected).
- **FR-015**: The operator MUST be able to click a visible person in the live view to set them as the target mid-session, without stopping the session.
- **FR-016**: The operator MUST be able to clear the current target and return to "detect everyone" mode without stopping the session.

**Reliability**

- **FR-020**: Each camera MUST reconnect automatically when its stream drops, with a bounded backoff, and the live view MUST continue running for the other cameras during that reconnect.
- **FR-021**: The system MUST handle up to 3 cameras simultaneously without visible frame stuttering on the target hardware.
- **FR-022**: When the target cannot be confidently distinguished from another similarly-appearing person this frame (top two candidates too close in score), the system MUST NOT draw the red highlight — it MUST fall back to generic per-person boxes for that frame.

**Camera configuration**

- **FR-030**: The system MUST let the operator add a camera by specifying its type (local webcam or IP camera) and value (device index or RTSP URL) and a display name.
- **FR-031**: The system MUST provide a Test action per camera entry that confirms reachability before saving, and MUST NOT save unreachable cameras without explicit operator override.
- **FR-032**: The system MUST let the operator remove a camera.
- **FR-033**: Camera configuration MUST persist across application restarts.

**Person enrollment**

- **FR-040**: The system MUST let the operator enroll a person by selecting one or more reference image files and providing a display name.
- **FR-041**: The system MUST reject reference images in which no person can be detected, with a clear message, and MUST NOT save a person who has zero usable reference images.
- **FR-042**: The system MUST let the operator remove an enrolled person.
- **FR-043**: Enrolled persons MUST persist across application restarts.
- **FR-044**: The system MUST also support a "target from image" flow that uses a reference photo for the current session only, without adding it to the enrolled persons list.

**Session lifecycle and summary**

- **FR-050**: When the operator clicks Start, the system MUST validate that at least one camera is selected and (if a persisted target is chosen) that the target is valid, before entering the running state.
- **FR-051**: When the operator clicks Stop, the system MUST end the session cleanly within 2 seconds and display a summary containing: session duration, cameras used, target name (or "none"), and the set of cameras on which the target was seen.
- **FR-052**: The system MUST display the session summary in-GUI (no external PDF/report tooling is required).

**Code and data organization**

- **FR-060**: All source code, configuration, persistent data, and model weights for this feature MUST live under a single top-level folder within the repository.
- **FR-061**: The feature folder MUST contain no more than a small, reviewable set of source files (target: ≤ 12 source files, excluding model weights and third-party assets).
- **FR-062**: Persistent data (cameras, enrolled persons) MUST be stored as plain files under the feature folder (no database).

### Key Entities

- **Camera**: A configured video source the operator can include in a session. Attributes: display name, source type (local webcam or IP camera), source value (device index or URL), last-known reachability.
- **Enrolled Person**: A person the operator has registered for future targeting. Attributes: display name, one or more reference images, appearance features extracted from those images.
- **Session**: A single Start-to-Stop run. Attributes: start time, stop time, cameras used, target (or none), cameras on which the target was seen, whether it ended normally or due to error.

### Out of Scope (explicit, for this feature)

These were present in branch 004 and are intentionally excluded here to keep the feature small and reliable:

- Historical / after-the-fact query of recorded footage. This feature is live-only.
- Operator / admin roles, access control, access-denied auditing.
- JSONL audit log of every session.
- PDF report generation.
- Alerting into external systems (email, SMS, Slack).
- Multi-user concurrency. One operator at a time, on the machine where the app runs.
- Recording of footage. The existing DVR already records; this tool is a live consumer.
- All other Layer-2 AI features (face attendance, fight detection, intrusion, crowd density, after-hours alert, etc.) — those are separate features on separate branches.

Excluding these is a scope decision, not a technical limitation. If stakeholders approve this feature, any of them can be layered in later as additions without breaking this feature's simple shape.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001** (time-to-demo): From launching the app with pre-configured cameras and one enrolled person, the operator can have a running live session with the target highlighted in **under 15 seconds** of wall-clock time.
- **SC-002** (enrollment speed): Given a reference photo on disk, the operator can complete enrollment end-to-end in **under 30 seconds**.
- **SC-003** (camera setup speed): Given a known RTSP URL or webcam index, the operator can add and successfully test a camera in **under 60 seconds**.
- **SC-004** (stability): A 10-minute continuous session across 2 cameras shows zero crashes, zero frozen tiles, zero stale bounding-box overlays, and zero unhandled error dialogs.
- **SC-005** (reconnect): When one camera's network is cut and restored during a session, the tile shows a reconnecting state and returns to live **within 10 seconds** of the stream becoming available, while other cameras remain unaffected.
- **SC-006** (cross-camera hand-off): When the target walks out of one camera's view and into another's, the red highlight appears on the new camera **within 3 seconds** of them entering its field of view.
- **SC-007** (UI simplicity): A non-technical reviewer who has never used the app can be talked through a successful demo (enroll → configure one camera → start → stop) in **under 3 minutes**, with no reference to documentation.
- **SC-008** (codebase simplicity): The entire feature fits in **one folder** with **no more than 12 source files** (excluding model weights). A reviewer can read the whole feature source in under an hour.
- **SC-009** (proposal readiness): The app starts cleanly, runs the demo, and exits cleanly **10 consecutive times** without manual intervention between runs. No "restart the computer" workarounds.
- **SC-010** (false-positive restraint): When two similarly-dressed people are on camera at the same time and only one is the target, the system either correctly identifies the target or shows no red highlight for that frame — it does NOT flip the red highlight onto the wrong person.

## Assumptions

These assumptions are used instead of `[NEEDS CLARIFICATION]` markers because they match the project context in CLAUDE.md and the proven behavior of poc2:

- **Hardware**: Runs on a machine with an NVIDIA CUDA GPU (RTX class or better). Consistent with the AI server hardware selection in CLAUDE.md.
- **Operator placement**: The operator runs the app on the machine with the GPU and the display. No remote / web access is part of this feature.
- **Camera count**: Up to 3 cameras concurrently during a session. Matches the 004 precedent and poc2 validation.
- **Network**: Cameras reachable over the same LAN as the host, either directly (IP camera) or via the DVR (RTSP channel URL). No cloud cameras.
- **Detection model**: A pre-trained person-detection model and a pre-trained body appearance model are already available locally (as in poc2). Models themselves are not part of this feature's code deliverable — only the integration is.
- **Data storage**: Plain files in the feature folder. No database server required.
- **Platform**: Windows or Linux. Matches the development environment (Windows) and the target server OS (Ubuntu).
- **Launch model**: Single process, single GUI window. A command-line launch command is acceptable; a desktop shortcut to that command is acceptable.

## Dependencies

- A working person-detection model (same one poc2 uses) is present in the feature folder or a predictable shared location.
- A working body-appearance model (same one poc2 uses) is present.
- The AI server hardware is available for demo rehearsal. Development on a developer laptop with a GPU is acceptable; the proposal demo will run on the server.
- Cameras used for the demo are physically installed and producing frames via RTSP (or a laptop webcam for rehearsal).
