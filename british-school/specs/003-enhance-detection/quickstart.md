# Quickstart: Enhanced Detection — YOLOv8s
**Branch**: `003-enhance-detection`

---

## What Changed from 002

- Model upgraded **YOLOv8n → YOLOv8s** (+7.6 mAP, ~3.5× more parameters)
- Orphaned files removed (`stream_processor.py`, `templates/`, duplicate root `.pt` files)
- All other behaviour identical: same RTSP config, same controls, same pipeline

---

## Prerequisites

- Windows 11, Python 3.10+
- NVIDIA RTX 2080 Ti, CUDA 12.7 driver
- DVR reachable at `<private-ip>:554` (Camera 07)
- Dependencies already installed: `ultralytics>=8.2`, `supervision>=0.21`, `opencv-python>=4.8`

---

## First-Time Setup After Upgrade

1. Delete any old cached engine (it was compiled for yolov8n, not yolov8s):
   ```bash
   cd "e:\British School\poc"
   del yolov8n.engine
   ```

2. The app will auto-download `yolov8s.pt` from Ultralytics on first launch, or pre-download:
   ```bash
   python -c "from ultralytics import YOLO; YOLO('yolov8s.pt')"
   ```
   This saves `yolov8s.pt` to the current directory (run from `poc/`).

---

## Run

```bash
cd "e:\British School\poc"
python app.py
```

### First-run console output (TRT compile ~2–4 min):
```
[TRT] TensorRT available. Compiling engine (~2 min on first run)...
[TRT] Engine saved to: ...yolov8s.engine
[AI]  Model ready. Runtime: tensorrt
[CAM] Connecting...
[CAM] Connected. Streaming at ~15 fps
```

### Subsequent runs (cached engine, <2 s startup):
```
[TRT] Loading cached engine: yolov8s.engine
[AI]  Model ready. Runtime: tensorrt
[CAM] Connected. Streaming at ~15 fps
```

### CUDA fallback (if TRT not installed):
```
[WARN] TensorRT not available — falling back to CUDA inference
[AI]  Model ready. Runtime: cuda
```

---

## Controls

| Key | Action |
|-----|--------|
| `Q` | Quit |
| `R` | Reset IN/OUT counts + clear track history |

---

## Clean File Layout (after 003)

```
poc/
├── app.py           # Entry point — display loop, keypress
├── config.py        # Constants: RTSP URL, model paths, thresholds
├── inference.py     # InferenceEngine — model, ByteTrack, LineZone
├── reader.py        # FrameReader — grab() loop, auto-reconnect
├── requirements.txt # pip dependencies
├── yolov8s.pt       # Model weights
├── yolov8s.engine   # TRT engine (auto-generated on first run)
├── run.bat          # Operator shortcut
└── RESULTS.md       # Stability test notes
```

---

## Tuning (config.py)

| Constant | Default | Effect |
|----------|---------|--------|
| `CONFIDENCE` | `0.40` | Lower = more detections; higher = fewer false positives |
| `INFER_IMGSZ` | `320` | Raise to `640` for better accuracy at cost of ~2× latency |
| `LINE_Y_NORM` | `0.45` | Counting line position — fraction from top of frame |
| `TRACK_BUFFER` | `45` | Frames to keep lost tracks (3 s at 15 fps) |
