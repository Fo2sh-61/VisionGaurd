# Quickstart: Low-Latency Single-Camera People Counting

**Branch**: `002-low-latency-counting`

---

## Prerequisites

- Windows 11, Python 3.10+
- NVIDIA RTX 2080 Ti, CUDA 12.7 driver installed
- DVR reachable at `<private-ip>:554`

## Install

```bash
cd "e:\British School\poc"
pip install -r requirements.txt
```

## First Run (TensorRT compilation)

On first launch the app will compile a TensorRT engine (~1–3 minutes). Subsequent launches skip this step and load the cached engine in <1 second.

```bash
python app.py
```

Console output on first run:
```
[TRT] TensorRT available. Compiling engine (this takes ~2 min on first run)...
[TRT] Engine saved to: yolov8n.engine
[AI]  Model ready. Runtime: tensorrt
[CAM] Connecting...
[CAM] Connected. Streaming at ~15 fps
```

Console output on subsequent runs:
```
[TRT] Loading cached engine: yolov8n.engine
[AI]  Model ready. Runtime: tensorrt
[CAM] Connected. Streaming at ~15 fps
```

If TensorRT is not installed:
```
[WARN] TensorRT not available — falling back to CUDA inference
[AI]  Model ready. Runtime: cuda
```

## Controls (display window)

| Key | Action |
|-----|--------|
| `Q` | Quit the application |
| `R` | Reset IN/OUT counts to zero (also clears track history) |

## File Layout

```
poc/
├── app.py          # Entry point — main display loop, keypress handling
├── config.py       # All tunable constants (RTSP URL, confidence, line position)
├── reader.py       # FrameReader — dedicated RTSP grab() thread
├── inference.py    # InferenceEngine — TRT/CUDA + ByteTrack + LineZone
└── yolov8n.engine  # Auto-generated on first run (TensorRT cache)
```

## Tuning

Edit `config.py` to adjust:
- `CONFIDENCE` — lower = more detections, higher = fewer false positives (default: 0.40)
- `INFER_IMGSZ` — inference resolution (default: 320; increase to 640 for better accuracy at cost of latency)
- `LINE_Y_NORM` — counting line vertical position as fraction of frame height (default: 0.45)
