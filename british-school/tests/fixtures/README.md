# Test Fixtures

This directory holds binary test assets referenced by `tests/test_*.py`.
These files are **not included in git** — they must be supplied locally
before running the Phase 2+ test suite.

## Required Assets

| Filename | Used by | Description |
|----------|---------|-------------|
| `person_crop.jpg` | `test_body_matcher.py` | Tight crop of a full person (head-to-knees). Used to verify OSNet embedding extraction. |
| `face_reference.jpg` | `test_face_matcher.py`, `test_enroll_db.py` | Clean frontal face of a reference person. |
| `face_same_person.jpg` | `test_face_matcher.py` | Second frontal face of the *same* person as `face_reference.jpg` (different photo). |
| `same_person_crop.jpg` | `test_reid_engine.py` | Full-body crop of the same person as `face_reference.jpg`. |
| `different_person_crop.jpg` | `test_reid_engine.py` | Full-body crop of a *different* person (negative control). |
| `frame_with_person.jpg` | `test_detector.py` | Full camera frame containing at least one visible person. |
| `empty_corridor.jpg` | `test_detector.py` | Full camera frame with no people (negative control). |
| `test_clip_30s.mp4` | `test_footage_reader.py`, `test_realtime_latency.py` | 30-second video clip at ≥ 1 fps, containing a person walking through. |

## Sourcing Guidance

- All images should match the target deployment resolution (analog CCTV
  480p range is acceptable — do not use studio-quality portraits).
- Face images need only be large enough for YuNet to detect a face
  (typical minimum ~60×60 pixels in the face region).
- For the 30-second clip, record with a webcam or use a school test feed.
  Keep it short — it runs on every test execution.
- Do **not** commit these files to git. They may contain identifiable
  biometric data. Enforce locally via `.gitignore` if needed.
