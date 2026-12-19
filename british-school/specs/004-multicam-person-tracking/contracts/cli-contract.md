# CLI Contract: tracking_query.py
**Phase 1 Output** | Branch: `004-multicam-person-tracking` | Updated: 2026-04-20

Entry point: `python src/cli/tracking_query.py`

---

## Real-Time Mode — Start a Live Session

```
python src/cli/tracking_query.py realtime \
  --person-id <profile_id> \
  --cameras <source1>[,<source2>[,<source3>]] \
  [--timeout <minutes>] \
  [--operator <username>]
```

`--cameras` accepts one of: webcam device index (e.g., `0`), RTSP URL (e.g., `rtsp://...`), or a pre-configured camera ID from `cameras.yaml`. Mixed types allowed (e.g., `0,rtsp://<private-ip>:554/stream1`).

Each RTSP source entered at runtime prompts for a display name if not provided via `--names`.

**Behaviour**: Opens cv2 window showing all camera feeds side by side. Bounding box + confidence label drawn on detected person. Live sighting log printed to terminal. Audio beep on each confirmed detection. Press `Q` to stop, or session stops at timeout.

---

## Historical Search Mode — Run a Query

```
python src/cli/tracking_query.py query \
  --person-id <profile_id> \
  --cameras <source1>[,<source2>[,<source3>]] \
  --start "YYYY-MM-DD HH:MM:SS" \
  --end   "YYYY-MM-DD HH:MM:SS" \
  [--output <path/to/report.pdf>] \
  [--operator <username>]
```

---

## Exit Codes (both modes)

| Code | Meaning |
|------|---------|
| 0 | Completed successfully, report generated |
| 1 | Completed but no sightings above threshold |
| 2 | Input validation error |
| 3 | System busy — another session/query is running |
| 4 | Camera source unreachable |
| 5 | Processing timeout (historical mode) |
| 10 | Access denied |

---

## Stdout (JSON summary on completion)

```json
{
  "mode": "realtime",
  "session_id": "<uuid>",
  "person_name": "Ahmed Hassan",
  "cameras": [
    {"id": "cam-0", "display_name": "Laptop Webcam", "type": "webcam"},
    {"id": "rtsp://...", "display_name": "Corridor IP Cam", "type": "ip_camera"}
  ],
  "duration_seconds": 142,
  "confirmed_sightings": 4,
  "uncertain_sightings": 1,
  "report_path": "data/reports/<uuid>.pdf"
}
```

---

## Management Commands

```bash
# List enrolled persons
python src/cli/tracking_query.py list-persons

# List pre-configured cameras (and test reachability)
python src/cli/tracking_query.py list-cameras

# Validate a camera source before a session
python src/cli/tracking_query.py validate-camera --source 0          # webcam
python src/cli/tracking_query.py validate-camera --source rtsp://... # IP/DVR

# Enroll a person (Admin only)
python src/cli/tracking_query.py enroll \
  --name "Full Name" --role "Teacher" --department "Science" \
  --staff-id "ST-001" \
  --face-images face1.jpg [face2.jpg ...] \
  --body-images body1.jpg [body2.jpg ...] \
  --operator <admin_username>
```

---

## Configuration Contract

`config/tracking_config.yaml`:
```yaml
thresholds:
  cross_camera_match: 0.48
  face_confirmation:  0.55
  match_margin:       0.06
  high_label:         0.80
  medium_label:       0.60
  low_label:          0.48

fusion:
  body_weight:   0.60
  color_weight:  0.40
  face_override: true

realtime:
  target_latency_ms:     2000
  session_timeout_min:   30
  display_width_per_cam: 640
  display_height:        480
  beep_frequency_hz:     1000
  beep_duration_ms:      150

historical:
  frames_per_second:     1
  merge_gap_seconds:     5.0
  max_processing_seconds: 300

query:
  max_cameras: 3
  single_lock: true

report:
  thumbnail_size: [128, 256]
  uncertain_section: true
```
