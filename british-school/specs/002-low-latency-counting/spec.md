# Feature Specification: Low-Latency Single-Camera People Counting

**Feature Branch**: `002-low-latency-counting`
**Created**: 2026-03-11
**Status**: Draft
**Input**: User description: "my first priority is the minimum latency and max fps consumption of the camera (minimum frame drops), I need to make this poc with just 1 camera from a DVR for now and apply the counting feature only. I think we will need to prepare TensorRT engine for faster responce. latency and minimum frame drops is very important because the camera in use provide me with only ~15 fps"

---

## Clarifications

### Session 2026-03-11

- Q: If TensorRT compilation fails on startup, what should the system do? → A: Fall back to standard CUDA inference, print a warning, continue running.
- Q: Should the operator be able to reset IN/OUT counts mid-session without restarting? → A: Yes — pressing `R` in the display window resets IN/OUT counts to zero instantly.

---

## User Scenarios & Testing *(mandatory)*

### User Story 1 — Real-Time Live View with People Count Overlay (Priority: P1)

A security operator opens the monitoring application and immediately sees a live video feed from Camera 07. The feed is smooth, with minimal delay from real-world events to display. A live people count is overlaid directly on the video. The operator can tell at a glance how many people are currently in frame.

**Why this priority**: This is the core deliverable. All other value depends on the feed being live and the count being visible. A frozen or delayed feed makes the system unusable.

**Independent Test**: Can be fully tested by launching the app, watching Camera 07 for 60 seconds, and verifying the feed updates continuously with a visible person count — delivers the entire POC value on its own.

**Acceptance Scenarios**:

1. **Given** the application is running and the DVR is reachable, **When** the operator opens the viewer, **Then** a live video feed from Camera 07 appears within 5 seconds with no more than 2 seconds of display lag behind real-world events.
2. **Given** one or more people are visible in the camera frame, **When** the frame is rendered, **Then** a person count number is displayed as an overlay on the video.
3. **Given** no people are in frame, **When** the frame is rendered, **Then** the count overlay shows zero and no false detections are displayed.
4. **Given** TensorRT compilation fails at startup, **When** the application initialises, **Then** it prints a clear warning and continues using standard CUDA inference without crashing.

---

### User Story 2 — Line-Crossing Entry/Exit Count (Priority: P2)

The operator needs to know how many people have entered and exited a defined zone boundary (e.g., a doorway). The system tracks cumulative IN and OUT counts from the moment the application starts. These counts are shown persistently on screen alongside the live feed.

**Why this priority**: This is the primary business metric for people counting in a school environment — total throughput, not just instantaneous presence.

**Independent Test**: Can be tested by walking in front of the camera, crossing a defined line, and verifying that the IN count increments on crossing in one direction and OUT count increments in the other.

**Acceptance Scenarios**:

1. **Given** a person crosses the counting line from bottom to top, **When** their full crossing is detected, **Then** the IN counter increments by 1.
2. **Given** a person crosses the counting line from top to bottom, **When** their full crossing is detected, **Then** the OUT counter increments by 1.
3. **Given** a person walks parallel to the line without crossing it, **When** observed over 10 seconds, **Then** neither counter changes.
4. **Given** multiple people cross simultaneously, **When** each crossing is completed, **Then** each person's crossing is counted independently.
5. **Given** the operator presses `R`, **When** the keypress is registered, **Then** both IN and OUT counts reset to zero and the overlay reflects this within the next rendered frame.

---

### User Story 3 — Graceful Recovery from Stream Interruption (Priority: P3)

If the RTSP connection to the DVR drops (network blip, DVR restart), the system automatically reconnects and resumes counting without requiring manual intervention.

**Why this priority**: Important for unattended operation, but the POC can still demonstrate value without it. Stability matters for real deployment.

**Independent Test**: Can be tested by temporarily disconnecting the network to the DVR and verifying the application displays a "Reconnecting" state and resumes within 10 seconds of the connection being restored.

**Acceptance Scenarios**:

1. **Given** the stream is live, **When** the DVR connection drops, **Then** the display shows a "Reconnecting" indicator within 3 seconds.
2. **Given** the stream has dropped, **When** the DVR becomes reachable again, **Then** the system automatically reconnects and resumes live display within 10 seconds without any user action.
3. **Given** a reconnection occurs, **When** the live feed resumes, **Then** cumulative IN/OUT counts from before the interruption are preserved.

---

### Edge Cases

- What happens when a person is partially visible at the frame boundary — partially cut off by the edge?
- How does the system handle a person who stops directly on the counting line for an extended time?
- What happens if two people cross the line simultaneously in opposite directions?
- What if the DVR sub-stream delivers frames below 10 fps due to network congestion?
- What if a person is detected but their trajectory cannot be tracked (e.g., they appear and disappear within 1 frame)?

---

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST display a live video feed from a single designated camera (Camera 07, DVR channel 702) with no more than 2 seconds of end-to-end display latency.
- **FR-002**: The system MUST consume every frame delivered by the camera stream and drop no more than 1 in every 15 frames under normal operating conditions.
- **FR-003**: The system MUST detect and count people present in each frame using an AI model optimised for the available GPU hardware.
- **FR-004**: The system MUST maintain a persistent cumulative count of people crossing a defined line in both directions (IN and OUT) from application start.
- **FR-005**: The system MUST display the current IN count, OUT count, and instantaneous person count (number of people currently visible in frame) as a visible overlay on the live feed.
- **FR-006**: The system MUST use a GPU-accelerated inference runtime (TensorRT engine) to minimise per-frame processing time and avoid frame drops caused by inference latency. If TensorRT is unavailable or compilation fails, the system MUST fall back to standard CUDA inference, log a clear warning, and continue operating.
- **FR-007**: The system MUST separate video frame acquisition from inference processing so that frame reading is never blocked by AI computation.
- **FR-008**: The system MUST automatically reconnect to the RTSP stream within 10 seconds if the connection is lost, without requiring user action.
- **FR-009**: The AI model MUST be compiled into a TensorRT engine on first launch and cached to disk so subsequent launches load the optimised engine directly. If compilation fails, the system falls back per FR-006.
- **FR-010**: The counting logic MUST use persistent object tracking so that the same physical person is not counted multiple times as they move through the frame.
- **FR-011**: The operator MUST be able to reset the IN and OUT counts to zero at any time during a session by pressing the `R` key in the display window, without restarting the application.

### Key Entities

- **Camera Stream**: A single RTSP sub-stream from a DVR channel, delivering ~15 fps H.265 video at sub-720p resolution.
- **Detection**: A single instance of a person identified by the AI model in one video frame, described by a bounding box and confidence score.
- **Track**: A persistent identity assigned to a detected person across multiple consecutive frames by a tracking algorithm.
- **Counting Line**: A line segment fixed at the horizontal midline of the frame; crossings in each direction increment IN or OUT counters.
- **Session Count**: Cumulative IN and OUT totals maintained from application start until the application exits or is reset.
- **Inference Runtime**: The active execution path — either TensorRT engine (preferred) or standard CUDA (fallback).

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: The live video feed is displayed with no more than 2 seconds of end-to-end latency (real-world event to screen) under normal network conditions.
- **SC-002**: The system processes and displays at least 13 out of every 15 frames delivered by the camera (≤13% frame drop rate) during continuous operation.
- **SC-003**: First frame appears on screen within 5 seconds of application launch (excluding initial one-time model compilation).
- **SC-004**: The TensorRT engine compiles once on first launch and loads from cache on all subsequent launches, reducing startup time by at least 60% after first run.
- **SC-005**: People crossing the counting line are detected and counted with fewer than 5% missed crossings when a single person crosses clearly and at normal walking speed.
- **SC-006**: The system runs continuously for at least 30 minutes without a crash, memory leak, or frame rate degradation greater than 20%.
- **SC-007**: Following a stream disconnection, the system resumes displaying live video within 10 seconds of the DVR becoming reachable again.
- **SC-008**: When TensorRT is unavailable, the system starts and operates correctly using CUDA fallback, with a visible warning printed at launch.
- **SC-009**: Pressing `R` in the display window resets IN and OUT counts to zero within one rendered frame, with no application restart required.

---

## Assumptions

- The DVR is accessible via RTSP at `<private-ip>:554`, channel `702` (Camera 07 sub-stream).
- The camera delivers approximately 15 fps H.265 (HEVC) encoded video.
- The GPU available is an NVIDIA RTX 2080 Ti (8 GB VRAM, CUDA 12.7) — sufficient for TensorRT-accelerated YOLOv8 inference.
- TensorRT is the preferred inference runtime; if unavailable, standard CUDA inference is the fallback.
- The counting line position is fixed at the horizontal midline of the frame and is not configurable via UI for this POC.
- The display is a local window on the same machine running inference (not a browser/remote client) to eliminate network streaming as a latency variable.
- Cumulative counts reset when the application restarts — persistence across sessions is out of scope for this POC.
- Only one person-class detection is required; vehicle, animal, or other object detection is out of scope.

---

## Out of Scope

- Multi-camera support (future phase)
- Browser-based or remote streaming display
- Persistent count storage across application restarts
- Configurable counting line via UI
- Alert or notification system
- Integration with any external dashboard or database
