# British School Development Guidelines

Auto-generated from all feature plans. Last updated: 2026-03-11

## Active Technologies
- Python 3.10+ + ultralytics ≥8.2, supervision ≥0.21, opencv-python ≥4.8, torch (CUDA 12.7) (003-enhance-detection)
- Filesystem only — `.pt` weights, `.engine` TRT cache in `poc/` (003-enhance-detection)
- Python 3.10+ + ultralytics ≥8.2 (YOLOv8), torchreid (OSNet AIN), opencv-python ≥4.8, torch (CUDA 12.7), reportlab (PDF), pyyaml, numpy (004-multicam-person-tracking)
- Filesystem — `.pkl` enrollment gallery, `.jsonl` audit log, `.jpg` thumbnails, `.pdf` reports (all in `data/`, git-ignored) (004-multicam-person-tracking)

- Python 3.10+ + ultralytics ≥8.2, supervision ≥0.21, opencv-python ≥4.8, numpy, torch (CUDA 12.7) (002-low-latency-counting)

## Project Structure

```text
src/
tests/
```

## Commands

cd src; pytest; ruff check .

## Code Style

Python 3.10+: Follow standard conventions

## Recent Changes
- 004-multicam-person-tracking: Added Python 3.10+ + ultralytics ≥8.2 (YOLOv8), torchreid (OSNet AIN), opencv-python ≥4.8, torch (CUDA 12.7), reportlab (PDF), pyyaml, numpy
- 003-enhance-detection: Added Python 3.10+ + ultralytics ≥8.2, supervision ≥0.21, opencv-python ≥4.8, torch (CUDA 12.7)

- 002-low-latency-counting: Added Python 3.10+ + ultralytics ≥8.2, supervision ≥0.21, opencv-python ≥4.8, numpy, torch (CUDA 12.7)

<!-- MANUAL ADDITIONS START -->
<!-- MANUAL ADDITIONS END -->
