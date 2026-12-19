# POC Stability Results

## 003-enhance-detection — 2026-03-12

### File Layout Check (T007) — PASS
```
poc/
  app.py, config.py, inference.py, reader.py,
  requirements.txt, yolov8s.pt, run.bat, RESULTS.md, __pycache__/
```
All orphaned files removed. No stream_processor.py, no templates/, no yolov8n.* files.

### Smoke Test (T005) and Sustained Run (T006) — PENDING
Run `python app.py` from `poc/` against camera at <private-ip> and fill in:

| Run date | Model | Runtime | Observed FPS | Latency (approx) | Memory stable? | Notes |
|---|---|---|---|---|---|---|
| — | yolov8s | — | — | — | — | — |

## How to measure

- **FPS**: read from console `[AI] X.X inference fps` lines printed every 5 s
- **Latency**: clap hands in front of camera — count frames until the clap appears on screen
- **Memory**: open Task Manager → python.exe process → watch Private Bytes over 30 min
