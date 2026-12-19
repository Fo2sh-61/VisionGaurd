# Demo Script — Constrained Multi-Camera Person Tracking

**Feature**: 004-multicam-person-tracking
**Intended audience**: Operator running the stakeholder demo, plus anyone re-running the acceptance tests in the future.
**Prerequisites**: Implementation complete through Phase 6 (T040). `pytest tests/ -v` shows only fixture-gated skips.

This script is the canonical step-by-step for both the **Real-Time demo** (primary) and the **Historical demo** (secondary). Follow it exactly — no improvisation during the stakeholder session.

---

## 0. One-time Setup (before the demo day)

1. Activate the project venv:
   ```bash
   cd "E:\British School"
   .venv\Scripts\activate
   ```

2. Copy and populate live config files (git-ignored):
   ```bash
   copy config\cameras.yaml.template config\cameras.yaml
   copy config\users.yaml.template   config\users.yaml
   ```

3. Edit `config/cameras.yaml` to list the **two** demo cameras. Example:
   ```yaml
   cameras:
     - camera_id:      "cam-a"
       display_name:   "Laptop Webcam"
       source_type:    "webcam"
       source_value:   0
       location_label: "Operator workstation"

     - camera_id:      "cam-b"
       display_name:   "Corridor IP Cam"
       source_type:    "ip_camera"
       source_value:   "rtsp://REDACTED:REDACTED@<private-ip>:554/stream1"
       location_label: "Corridor outside lab B"
   ```

4. Edit `config/users.yaml`:
   ```yaml
   admins:
     - admin1
   operators:
     - op1
   ```

5. Verify re-ID engine loads without error:
   ```bash
   .venv\Scripts\python.exe -c "import sys; sys.path.insert(0,'src'); from tracking.reid_engine import ReIDEngine; ReIDEngine(); print('OK')"
   ```

6. Verify both cameras are reachable from the demo machine:
   ```bash
   .venv\Scripts\python.exe src\cli\tracking_query.py list-cameras
   ```
   Expected: JSON with `reachable: true` for every listed camera.

---

## 1. Enroll the Demo Person (admin-only; do once per demo)

Collect **2 frontal face images** and **2 body images** of the volunteer, saved under a working folder. Then:

```bash
.venv\Scripts\python.exe src\cli\tracking_query.py enroll ^
  --name       "Ahmed Hassan" ^
  --role       "Teacher" ^
  --department "Science" ^
  --staff-id   "ST-001" ^
  --face-images data\enrolled\images\ahmed\face1.jpg data\enrolled\images\ahmed\face2.jpg ^
  --body-images data\enrolled\images\ahmed\body1.jpg data\enrolled\images\ahmed\body2.jpg ^
  --operator   admin1
```

Expected stdout:
```json
{"profile_id": "<uuid>", "name": "Ahmed Hassan"}
```
Record the `profile_id` — you'll pass it to `--person-id` below.

Verify:
```bash
.venv\Scripts\python.exe src\cli\tracking_query.py list-persons
```

---

## 2. Real-Time Mode Demo (PRIMARY)

### 2.1 Start the session

```bash
.venv\Scripts\python.exe src\cli\tracking_query.py realtime ^
  --person-id  <paste_profile_id_here> ^
  --cameras    cam-a,cam-b ^
  --operator   op1 ^
  --timeout    10
```

- A cv2 window opens showing both feeds side by side.
- Camera name is overlaid at the top of each feed.
- A recent-sightings sidebar appears on the right.

### 2.2 Walk the test route

1. Volunteer walks in front of **cam-a**.
2. Observe: bounding box + confidence label draw on the person within ≤ 2s.
3. Observe: short audio beep; new log entry appears in the sidebar: camera, timestamp, score, label (HIGH / MEDIUM).
4. Volunteer moves to **cam-b**.
5. Observe: second bounding box and log entry within ≤ 2s.

### 2.3 Stop and export

Press **Q** in the display window.
- Session ends, window closes.
- Stdout JSON summary prints with `session_id`, `confirmed_sightings`, `uncertain_sightings`, `report_path`.

Open the PDF:
```bash
start data\reports\<session_id>.pdf
```

Review that the PDF contains:
- Identity header with the enrolled person's name and photo
- Movement timeline table with thumbnails from both cameras
- Plain-language route summary
- Query-metadata footer

---

## 3. Historical Search Mode Demo (SECONDARY — run IMMEDIATELY after Real-Time)

### 3.1 Prepare the historical query

Use the **same time window** the Real-Time session just covered. Read `started_at` / `stopped_at` from the JSON that `realtime` printed, and round outward by 1 minute each side to be safe.

Example: if the Real-Time session ran 08:14:00 → 08:21:30, query 08:13:00 → 08:22:30.

### 3.2 Prepare recorded footage

Historical mode needs seekable footage:

- **If your cameras are DVR channels with RTSP time-seek**: pass them via `--cameras cam-a,cam-b` directly.
- **If you are demoing with webcams/IP cameras without time-seek** (common POC case): record each feed during the Real-Time session (using OBS, VLC, or ffmpeg), save as `data/demo/cam-a.mp4` and `data/demo/cam-b.mp4`, then use `--clip` overrides.

### 3.3 Run the query

With clip overrides (most common for POC):

```bash
.venv\Scripts\python.exe src\cli\tracking_query.py query ^
  --person-id  <same_profile_id> ^
  --cameras    cam-a,cam-b ^
  --start      "2026-04-20 08:13:00" ^
  --end        "2026-04-20 08:22:30" ^
  --operator   op1 ^
  --clip       cam-a=data\demo\cam-a.mp4 ^
  --clip       cam-b=data\demo\cam-b.mp4
```

Progress prints to stderr as each camera is scanned.

### 3.4 Compare with Real-Time

When it completes:
- Stdout JSON shows `query_id` and `report_path`.
- Open the PDF — the sightings should be the same people, same cameras, same approximate timestamps as the Real-Time session's PDF.
- Route summary sentence should describe the same path.

---

## 4. Anti-Demo — Show an UNCERTAIN Rejection

This proves the system does not silently upgrade weak matches.

1. Have a **different** volunteer walk the same route.
2. Re-run Real-Time mode with the enrolled person's `--person-id` unchanged.
3. Expected: detections appear but are labelled `UNCERTAIN` in grey. No beep. No HIGH/MEDIUM entries.
4. Open the PDF — the different person's sightings all land in the grey-backgrounded "Uncertain Sightings" section, never in the confirmed timeline.

Narrate this to stakeholders as **"the system is honest about what it doesn't know."**

---

## 5. Troubleshooting Quick Reference

| Symptom | First check |
|---------|-------------|
| `camera unreachable: …` at startup | Run `list-cameras`; ping the IP; confirm RTSP credentials in cameras.yaml |
| `SessionBusyError` / `QueryBusyError` | A previous session didn't release. Restart the CLI process. |
| `access denied: …` | Operator username not listed under `operators:` in `config/users.yaml` |
| No beep in Real-Time | Windows only: check `winsound` is available; `printf '\\a'` on Linux. Beep runs in daemon thread — errors are silent. |
| PDF missing / empty | Check `data/reports/<id>.pdf`. For zero-sighting case the PDF still generates with a "no sightings above threshold found" page. |
| Bounding box never appears | Re-run `list-persons` to confirm enrollment; run `pytest tests/test_reid_engine.py -v` with fixtures supplied. |
| Real-Time feels slow | `nvidia-smi` — confirm GPU is actually in use; confirm `imgsz=320` in `tracking_config.yaml`. |

---

## 6. Acceptance Criteria Mapping

The demo covers these spec criteria explicitly:

- **AC-001 / AC-008**: Sections 2 and 3 both generate Movement Tracking Reports.
- **AC-002**: Section 2.2 step 3 — HIGH-confidence bounding box with visible label.
- **AC-003**: Section 4 (anti-demo) proves UNCERTAIN section exists.
- **AC-004**: PDF movement timeline is sorted by timestamp — visible in the report.
- **AC-005**: If the volunteer does not appear at all, the PDF shows an explicit "No sightings above confidence threshold found" page.
- **AC-006**: Every `realtime` / `query` invocation writes one line to `data/audit/audit.jsonl`.
- **AC-007**: Section 5 row 3 (access denied) is exercised by attempting a `realtime` with an unknown operator.
- **AC-011**: Real-Time latency ≤ 2s is the primary observable in Section 2.2 — stakeholder-visible.

---

## 7. Post-Demo Cleanup

- Do NOT delete `data/reports/<session_id>.pdf` or `<query_id>.pdf` — these are the artifacts handed to stakeholders.
- Do NOT delete `data/audit/audit.jsonl` — mandatory audit retention per NFR-004.
- You MAY delete or archive `data/sightings/<id>/` thumbnail dirs older than 30 days (see spec § 16 retention).

**Everything in `data/` is git-ignored by design** — never commit biometric profiles, thumbnails, or audit logs.
