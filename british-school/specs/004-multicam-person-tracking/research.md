# Research: Constrained Multi-Camera Person Tracking
**Phase 0 Output** | Branch: `004-multicam-person-tracking` | Updated: 2026-04-20

---

## D-001 · Re-ID Engine Strategy

**Decision**: Two-layer matching — ArcFace face embedding (primary) + OSNet AIN body embedding (fallback). Final confidence = `max(face_sim, 0.85 × body_sim)` when both signals available; single-signal when only one available.

**Rationale**: poc2 already ships a battle-tested `body_reid.py` with OSNet AIN + batch GPU inference. poc1 has YuNet + ArcFace ONNX. Both are promoted to `src/tracking/` — not rebuilt. Face is the most discriminative signal. OSNet AIN reduces domain shift (lighting, viewpoints) better than plain OSNet (~91% vs ~85% Rank-1 on cross-domain benchmarks).

**Alternatives considered**: Color histogram only (too weak as primary), CLIP features (overkill), InsightFace buffalo_l (heavier dependency, deferred to MVP).

**Reuse**: `poc2/body_reid.py` → `src/tracking/body_matcher.py` | `poc1/face_utils.py` → `src/tracking/face_matcher.py`

---

## D-002 · Real-Time Display Technology

**Decision**: OpenCV `cv2.imshow` with horizontally stacked frames (`np.hstack`) for side-by-side multi-camera layout. Bounding boxes drawn with `cv2.rectangle` + `cv2.putText` overlays. Single named window for all cameras.

**Rationale**: poc2's `app.py` already implements exactly this pattern — a cv2 window showing multi-camera feeds with overlays. Reusing this approach means zero new display dependencies and a pattern that has already been tested on the school's DVR hardware. The overlay pipeline is: read frame → detect → draw bbox → hstack with other cameras → imshow.

**Alternatives considered**: PyQt/tkinter (heavier, slower to build), web UI (deferred to MVP per constitution § 2), separate windows per camera (less impressive for demo, harder to manage).

---

## D-003 · Audio Alert on Detection

**Decision**: Platform-aware one-liner. Windows: `winsound.Beep(1000, 150)` (1kHz, 150ms). Linux/Mac: `os.system("printf '\\a'")`. Wrapped in a non-blocking thread call so it never delays the display loop.

**Rationale**: A single beep on confirmed detection is the simplest possible implementation — one stdlib call, no dependencies. Runs in a daemon thread to avoid introducing any latency in the main processing loop.

**Alternatives considered**: pygame mixer (dependency), playsound library (dependency), silence (per spec FR-017 — audio alert is required).

---

## D-004 · Camera Source Abstraction

**Decision**: `CameraSource` dataclass with fields: `source_id` (str), `display_name` (str), `source_type` (`webcam` | `ip_camera` | `dvr_channel`), `source_value` (int for webcam, str RTSP URL for IP/DVR). `open() -> cv2.VideoCapture` handles all three types uniformly. Pre-flight `validate()` method opens+closes the source and returns `(ok: bool, error_message: str)` before any query begins.

**Rationale**: The operator must be able to use a webcam by index, an IP camera by RTSP URL, or a DVR channel by RTSP URL without code changes — only the source value differs. A uniform `CameraSource` abstraction means the rest of the pipeline (detection, display, query engine) never needs to know the source type. Pre-flight validation gives a clear error before wasting query time.

**RTSP options (for all RTSP sources)**: `OPENCV_FFMPEG_CAPTURE_OPTIONS = "rtsp_transport;tcp|fflags;nobuffer|flags;low_delay|max_delay;0|stimeout;5000000"` — inherited from poc2's proven config.

---

## D-005 · Latency Architecture for Real-Time Mode (≤2s Target)

**Decision**: Dedicated reader thread per camera (from poc2's `CameraReader` pattern) + inference thread. Reader threads write latest frame to a shared buffer (lock-protected). Inference thread reads latest frame, runs YOLO + re-ID, emits sighting event. Frame-skipping is acceptable — if inference is slower than the camera, older frames are dropped. This is the standard pattern for real-time CV pipelines.

**Latency budget for ≤2s end-to-end**:
- Frame capture to buffer: ~0ms (thread already running)
- YOLO detection (YOLOv8s, 320px, GPU): ~15–30ms
- OSNet embedding extraction: ~10–20ms
- ArcFace face check (when face visible): ~20–40ms
- Cosine similarity + decision: ~1ms
- cv2 draw + hstack + imshow: ~5–10ms
- **Total**: ~50–100ms per frame → well within 2s

**Alternatives considered**: Synchronous blocking inference (would serialize all cameras), asyncio (unnecessary complexity for 1-3 cameras).

---

## D-006 · Recorded Footage Access for Historical Mode

**Decision**: OpenCV `VideoCapture` with RTSP time-seek URL for Hikvision-compatible DVRs: `rtsp://REDACTED:REDACTED@ip:554/Streaming/tracks/<channel>?starttime=YYYYMMDDTHHmmssZ&endtime=...`. Local `.mp4`/`.avi` clip fallback for development and demo.

**Rationale**: School DVR at `<private-ip>` uses Hikvision-format RTSP URLs (confirmed in poc2 config). 1fps sampling reduces GPU load 15–25× vs full fps.

---

## D-007 · Sighting Deduplication

**Decision**: Merge consecutive detections of the same person (gap ≤ 5s on same camera) into one sighting. New sighting starts when gap > 5s or confidence drops. Gives "one sighting per visit" semantics.

**Rationale**: 1fps on a 2-minute camera presence = ~120 raw detections. Operators need "seen at Camera A at 08:14" not 120 rows.

---

## D-008 · PDF Report Generation

**Decision**: `reportlab` library for PDF. Handles multi-column layout, image embedding (thumbnails), table rendering, page breaks natively.

**Alternatives considered**: fpdf2 (weaker image handling), WeasyPrint (requires headless browser context).

---

## D-009 · POC2 Failures Documentation

Per constitution § 4, poc2 failures documented before redesign:

- **Live-only coupling**: poc2 assumes continuous live stream; no historical footage seek
- **No enrollment-based search**: poc2 tracks by runtime-learned gallery ID, not pre-enrolled profiles
- **Global tracker state leak**: `global_tracker.py` accumulates cross-camera state continuously; unusable for per-query scoped search
- **Display-only output**: cv2 window only; no structured report artifact

**Resolution**: New feature adds enrolled-profile-first matching, both real-time and historical modes, session-scoped state, and PDF output. Only `body_reid.py` and `reader.py` (pattern) promoted from poc2. `global_tracker.py`, `app.py`, `cam_server.py` not promoted.
