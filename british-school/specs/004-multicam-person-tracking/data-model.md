# Data Model: Constrained Multi-Camera Person Tracking
**Phase 1 Output** | Branch: `004-multicam-person-tracking` | Updated: 2026-04-20

---

## Entity Overview

```
EnrolledPerson ──── (1:N) ──── FaceEmbedding
EnrolledPerson ──── (1:N) ──── BodyEmbedding

CameraSource ──── (config or runtime) ── cv2.VideoCapture

LiveSession  ──── (N:1) ──── EnrolledPerson
LiveSession  ──── (N:M) ──── CameraSource
LiveSession  ──── (1:N) ──── Sighting
LiveSession  ──── (1:1) ──── AuditLogEntry

HistoricalQuery ──── (N:1) ──── EnrolledPerson
HistoricalQuery ──── (N:M) ──── CameraSource
HistoricalQuery ──── (1:N) ──── Sighting
HistoricalQuery ──── (1:1) ──── AuditLogEntry

Sighting ──────────────────────── ThumbnailFile (filesystem)
```

---

## EnrolledPerson

Stored in: `data/enrolled/profiles.pkl` (access-controlled, git-ignored)

| Field | Type | Description |
|-------|------|-------------|
| `profile_id` | str (UUID) | Unique, immutable after creation |
| `name` | str | Full display name |
| `role` | str | e.g., "Teacher", "Student", "Staff" |
| `department` | str | e.g., "Science", "Admin" |
| `staff_student_id` | str | Institutional ID number |
| `profile_photo_path` | Path | Display photo used in report identity header |
| `face_embeddings` | list[np.ndarray[512]] | L2-normalized ArcFace embeddings from reference face images |
| `body_embeddings` | list[np.ndarray[512]] | L2-normalized OSNet AIN embeddings from reference body images |
| `enrolled_at` | datetime | Enrollment timestamp |
| `enrolled_by` | str | Admin username who performed enrollment |

**Constraints**: At least one of `face_embeddings` or `body_embeddings` MUST be non-empty.

---

## CameraSource

Pre-configured sources in: `config/cameras.yaml` | Runtime-entered sources: ephemeral (not persisted)

| Field | Type | Description |
|-------|------|-------------|
| `camera_id` | str | Unique identifier (e.g., `"main-entrance"`, or auto-generated UUID for runtime entries) |
| `display_name` | str | Human-readable label shown in UI and reports (e.g., "Laptop Webcam", "Corridor IP Cam") |
| `source_type` | enum | `webcam` / `ip_camera` / `dvr_channel` |
| `source_value` | int \| str | Webcam: device index (int). IP/DVR: RTSP URL (str) |
| `location_label` | str \| None | Physical description — optional for runtime-entered sources |
| `is_preconfigured` | bool | True if from cameras.yaml; False if entered at runtime |
| `last_validated_at` | datetime \| None | Timestamp of last successful connectivity check |

**Constraints**:
- Pre-flight `validate()` MUST be called and return OK before any session/query begins
- `source_value` for webcam MUST be a non-negative integer
- `source_value` for IP/DVR MUST be a valid RTSP URL string starting with `rtsp://`
- `display_name` is REQUIRED for runtime-entered sources

---

## LiveSession

In-memory during execution; summary persisted to audit log.

| Field | Type | Description |
|-------|------|-------------|
| `session_id` | str (UUID) | Unique per session |
| `operator` | str | Username of operator who started session |
| `person_profile_id` | str | FK to EnrolledPerson.profile_id |
| `camera_sources` | list[CameraSource] | 1–3 sources selected |
| `started_at` | datetime | When session started |
| `stopped_at` | datetime \| None | When session ended |
| `stop_reason` | str | `operator_stopped` \| `timeout` \| `error` |
| `status` | str | `RUNNING` \| `COMPLETE` \| `FAILED` |
| `sightings` | list[Sighting] | All sightings collected during session |
| `export_triggered` | bool | Whether PDF report was generated at session end |

**Constraints**: Only one session may have `status = RUNNING` at any time.

---

## HistoricalQuery

In-memory during execution; summary persisted to audit log.

| Field | Type | Description |
|-------|------|-------------|
| `query_id` | str (UUID) | Unique per query |
| `operator` | str | Username of operator |
| `person_profile_id` | str | FK to EnrolledPerson.profile_id |
| `camera_sources` | list[CameraSource] | 1–3 sources selected |
| `time_window_start` | datetime | Start of footage time window |
| `time_window_end` | datetime | End of footage time window |
| `submitted_at` | datetime | When query was submitted |
| `completed_at` | datetime \| None | When results were ready |
| `status` | str | `RUNNING` \| `COMPLETE` \| `FAILED` \| `TIMEOUT` |
| `result_count` | int | Total sightings (confirmed + uncertain) |
| `export_triggered` | bool | Whether PDF report was generated |

**Constraints**:
- `time_window_end` > `time_window_start` (zero-length windows rejected)
- Only one HistoricalQuery may have `status = RUNNING` at any time

---

## Sighting

Used by both LiveSession and HistoricalQuery. Thumbnails written to `data/sightings/<session_or_query_id>/`.

| Field | Type | Description |
|-------|------|-------------|
| `sighting_id` | str (UUID) | Unique per sighting |
| `parent_id` | str | session_id or query_id |
| `camera_id` | str | Source camera ID |
| `camera_display_name` | str | Denormalized for report rendering |
| `timestamp` | datetime | When the sighting was detected |
| `confidence_score` | float | 0.0–1.0 combined score |
| `confidence_label` | str | `HIGH` / `MEDIUM` / `LOW` / `UNCERTAIN` |
| `is_uncertain` | bool | True if below confidence threshold |
| `thumbnail_path` | Path | Evidence crop (write-once) |
| `face_score` | float \| None | Raw face similarity (None if not detected) |
| `body_score` | float \| None | Raw body similarity |

**Confidence label thresholds** (from `tracking_config.yaml`):
- HIGH ≥ 0.80 | MEDIUM 0.60–0.79 | LOW 0.48–0.59 | UNCERTAIN < 0.48

---

## AuditLogEntry

Stored in: `data/audit/audit.jsonl` (append-only JSONL, write-once)

| Field | Type | Description |
|-------|------|-------------|
| `entry_id` | str (UUID) | |
| `mode` | str | `realtime` \| `historical` |
| `parent_id` | str | session_id or query_id |
| `operator` | str | |
| `person_profile_id` | str | |
| `person_name` | str | Denormalized |
| `camera_ids` | list[str] | |
| `started_at` | str (ISO8601) | |
| `ended_at` | str (ISO8601) \| None | |
| `status` | str | |
| `confirmed_count` | int | |
| `uncertain_count` | int | |
| `export_triggered` | bool | |
| `access_denied` | bool | True for unauthorized attempts |

---

## State Transitions

**LiveSession**:
```
[NOT STARTED]
     │ operator starts
  RUNNING ──────────────────────────────► FAILED  (camera error / exception)
     │ operator stops or timeout
  COMPLETE
     │ (automatic) PDF report generated
  [REPORT READY]
```

**HistoricalQuery**:
```
[NOT STARTED]
     │ operator submits
  RUNNING ──────────────────────────────► FAILED / TIMEOUT
     │ all cameras processed
  COMPLETE
     │ (automatic) PDF report generated
  [REPORT READY]
```

Both: a second operation submitted while one is RUNNING is rejected immediately.

---

## Data Storage Paths

| Data | Path | Git | Access |
|------|------|-----|--------|
| Enrolled profiles | `data/enrolled/profiles.pkl` | Ignored | Admin only |
| Reference images | `data/enrolled/images/<id>/` | Ignored | Admin only |
| Sighting thumbnails | `data/sightings/<id>/` | Ignored | Operator read |
| Audit log | `data/audit/audit.jsonl` | Ignored | Admin only |
| Camera config | `config/cameras.yaml` | Template committed | Admin only |
| User/role config | `config/users.yaml` | Template committed | Admin only |
| Tracking config | `config/tracking_config.yaml` | Committed (no secrets) | Admin editable |
