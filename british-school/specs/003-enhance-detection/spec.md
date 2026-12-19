# Feature Specification: Enhance Detection Accuracy, Reduce Latency, and Reorganize Project Files

**Feature Branch**: `003-enhance-detection`
**Created**: 2026-03-12
**Status**: Draft

## User Scenarios & Testing *(mandatory)*

### User Story 1 — Reliable Person Detection in Real-Time Feed (Priority: P1)

A security operator monitors the live camera feed and needs detected persons to be identified consistently, including at moderate distances and in crowded frames. With the current lightweight model, persons are frequently missed or detected with low confidence. The operator needs confidence that each visible person is detected and tracked.

**Why this priority**: Detection accuracy is the foundation of counting correctness. Missed detections directly cause wrong IN/OUT counts, undermining the entire feature.

**Independent Test**: Run the live feed with the improved model for 5 minutes while people walk through frame. Count manual vs system detections. Can be verified independently of latency or file cleanup.

**Acceptance Scenarios**:

1. **Given** a person is clearly visible in frame, **When** they walk toward the counting line, **Then** a bounding box and track ID appear within 1 second of entry.
2. **Given** 2–5 people are simultaneously in frame, **When** the system runs inference, **Then** all visible persons receive bounding boxes (no silent misses on clearly visible subjects).
3. **Given** the confidence threshold is set to 0.40, **When** a person is at moderate distance, **Then** detections are not skipped due to low model capacity.

---

### User Story 2 — Smooth Live Display with Minimal Frame Drops (Priority: P2)

The operator watches the live window and sees the feed as continuous and responsive. Currently, frames occasionally freeze or stutter. The display should feel live, not delayed or choppy.

**Why this priority**: A laggy or stuttering display makes the tool harder to trust and use during real monitoring.

**Independent Test**: Run for 10 minutes and observe display smoothness. Count visible freeze events (>0.5 s pause). Verifiable independently of model choice or file cleanup.

**Acceptance Scenarios**:

1. **Given** the pipeline is running normally, **When** no network issues occur, **Then** the display updates at least 10 times per second with no visible freeze lasting more than 0.5 s.
2. **Given** a person crosses the counting line, **When** the frame is displayed, **Then** the crossing and count increment are visible within 2 seconds of the physical event.
3. **Given** the stream reconnects after a drop, **When** the feed resumes, **Then** the display recovers and updates continuously within 5 seconds.

---

### User Story 3 — Clean, Navigable Project Structure (Priority: P3)

A developer (or the operator reviewing code) opens the project folder and can immediately understand which files are active and relevant. Extra files, dead code, and duplicate model weights not required by the running application are absent.

**Why this priority**: Reduces confusion and maintenance risk. Lower priority than detection and latency but important for long-term stability of the POC.

**Independent Test**: Open `poc/` folder in a file explorer. All files present are referenced by the running application. No orphaned scripts, extra templates, or duplicate model files exist.

**Acceptance Scenarios**:

1. **Given** a developer opens `poc/`, **When** they read the file list, **Then** every file maps to a clear, active purpose (no unused scripts, no duplicate .pt files, no dead templates).
2. **Given** the project root is opened, **When** model weights are needed, **Then** there is exactly one copy of each weight file in the correct location.
3. **Given** `python app.py` is run from `poc/`, **When** startup completes, **Then** all referenced files resolve correctly with no missing-file errors.

---

### Edge Cases

- What if the upgraded model runs too slowly to sustain real-time display on the current GPU? (Must fall back gracefully or have a config toggle to switch model size.)
- What if cleaning up files removes something that `app.py` actually imports? (Must verify all imports resolve before declaring cleanup complete.)
- What if the improved model changes the supervision API usage (e.g., different output shape)? (All downstream tracking and line-crossing logic must be verified after the model swap.)

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST use a more capable detection model than YOLOv8n that produces measurably more detections on the existing camera feed.
- **FR-002**: The system MUST maintain the TensorRT FP16 / CUDA fallback startup flow (no regression on inference path selection).
- **FR-003**: The system MUST display the live feed at a sustained rate of at least 10 visible updates per second under normal network and GPU conditions.
- **FR-004**: The system MUST preserve all existing functionality: auto-reconnect, ByteTrack tracking, LineZone IN/OUT counting, R-reset, Q-quit, HUD overlays.
- **FR-005**: The `poc/` directory MUST contain only files that are directly referenced by the running application; all unused or duplicate files MUST be removed.
- **FR-006**: The model weight file(s) MUST exist in exactly one location per weight variant — no duplicate copies across root and `poc/` directories.
- **FR-007**: The system MUST log inference FPS to the console so performance can be measured without external tools.

### Key Entities

- **Detection Model**: The YOLO model variant used for person detection. Switchable via `config.py` without code changes.
- **Pipeline Frame Rate**: The end-to-end rate (camera grab → inference → display) measured at the display thread.
- **Project File Set**: The canonical set of files under `poc/` that constitute the working application.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Visible persons in a test walk-through are detected with a miss rate below 20% (vs. current YOLOv8n which misses a significant portion at moderate distance).
- **SC-002**: The display window updates at least 10 times per second continuously over a 5-minute run with no freeze events longer than 0.5 seconds.
- **SC-003**: End-to-end latency (physical event to visible bounding box on screen) is at most 3 seconds under normal conditions.
- **SC-004**: The `poc/` directory contains 6 or fewer Python/config/requirements files, all of which are directly used by `app.py`.
- **SC-005**: `python app.py` starts and runs successfully with no import errors or missing-file warnings after the cleanup.
- **SC-006**: Console FPS log (printed every 5 seconds) shows sustained inference throughput of at least 8 fps under CUDA runtime.

## Assumptions

- The GPU in use supports the upgraded model at `imgsz=320` without running out of VRAM.
- "More powerful" means upgrading from YOLOv8n to YOLOv8s or YOLOv8m; the exact size is determined during planning based on observed FPS vs. accuracy trade-off.
- File cleanup targets `stream_processor.py`, `templates/`, and duplicate `.pt` files in the project root as the primary candidates for removal.
- No change to the RTSP connection parameters, DVR credentials, or camera channel.
