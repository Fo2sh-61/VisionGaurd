# Quickstart: Constrained Multi-Camera Person Tracking
**Branch**: `004-multicam-person-tracking` | Updated: 2026-04-20

---

## Prerequisites

- Python 3.10+, NVIDIA GPU (CUDA 12.7+)
- poc1 ONNX models present at `poc1/models/` (YuNet, ArcFace)
- torchreid will auto-download OSNet AIN weights on first run

## Install

```bash
pip install ultralytics>=8.2 opencv-python>=4.8 torch torchreid \
            reportlab pyyaml numpy supervision>=0.21
```

## Configure

```bash
cp config/cameras.yaml.template config/cameras.yaml
cp config/users.yaml.template   config/users.yaml
# Edit both files — add camera sources and user roles
```

## Enroll a Person

```bash
python src/cli/tracking_query.py enroll \
  --name "Ahmed Hassan" --role "Teacher" --department "Science" \
  --staff-id "ST-001" \
  --face-images data/reference/ahmed_face.jpg \
  --body-images data/reference/ahmed_body.jpg \
  --operator admin
```

Get the profile ID:
```bash
python src/cli/tracking_query.py list-persons
```

## Real-Time Demo (Primary)

```bash
# With laptop webcam only (quickest test)
python src/cli/tracking_query.py realtime \
  --person-id <id> --cameras 0 --operator operator1

# With webcam + IP camera
python src/cli/tracking_query.py realtime \
  --person-id <id> --cameras 0,rtsp://<private-ip>:554/stream1 \
  --operator operator1
```

Window opens with camera feeds side by side. Walk in front of the camera — bounding box appears within ≤2 seconds. Audio beep on each confirmed match. Press `Q` to stop. PDF report auto-generated.

## Historical Search

```bash
python src/cli/tracking_query.py query \
  --person-id <id> \
  --cameras main-entrance,corridor-b \
  --start "2026-04-20 08:00:00" \
  --end   "2026-04-20 12:00:00" \
  --operator operator1
```

## Test Camera Reachability

```bash
python src/cli/tracking_query.py validate-camera --source 0
python src/cli/tracking_query.py validate-camera --source rtsp://<private-ip>:554/stream1
```

## Run Tests

```bash
pytest tests/ -v
```

## Checkpoint Restore

See `checkpoints.md` at project root for milestone states and exact resume commands.
