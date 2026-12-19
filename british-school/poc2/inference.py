"""
Multi-camera inference engine (body-first).

Per camera: YOLO -> ByteTrack -> body embedding (cached) -> global ID.
Body embeddings extracted ONCE per new track + refreshed every 2s.
Face recognition is secondary — runs once per track, not every frame.
"""

import os
import queue
import sys
import threading
import time

import cv2
import numpy as np
import supervision as sv
from ultralytics import YOLO

import config
import color_matcher
from body_reid import BodyReID
from global_tracker import GlobalTracker

_HERE = os.path.dirname(os.path.abspath(__file__))
_POC1 = os.path.join(os.path.dirname(_HERE), "poc1")
if os.path.isdir(_POC1):
    sys.path.insert(0, _POC1)

EMB_REFRESH_INTERVAL = 2.0   # seconds — re-extract body embedding
FACE_RETRY_INTERVAL  = 5.0   # seconds — retry face recognition
MIN_BBOX_AREA        = 1500  # pixels — ignore tiny detections

# Adaptive gallery enrichment
ENRICH_MIN_AREA      = 3000  # px — larger than normal filter; small crops add noise
ENRICH_SHARPNESS     = 80.0  # Laplacian variance — reject blurry crops
ENRICH_ACTIVE_RATE   = 1.0   # seconds — capture interval during active window (first 30s)
ENRICH_IDLE_RATE     = 10.0  # seconds — capture interval after active window
ENRICH_ACTIVE_WINDOW = 30.0  # seconds — how long to run in active enrichment mode


class CameraEngine:
    """Per-camera YOLO + ByteTrack + cached body embeddings."""

    def __init__(self, cam_name: str, model: YOLO, body_reid: BodyReID,
                 global_tracker: GlobalTracker, recognizer=None,
                 recog_lock: threading.Lock | None = None):
        self.cam_name = cam_name
        self._model = model
        self._body_reid = body_reid
        self._global = global_tracker
        self._recognizer = recognizer
        self._recog_lock = recog_lock or threading.Lock()
        self._tracker = sv.ByteTrack(lost_track_buffer=config.TRACK_BUFFER)

        # Embedding cache: local_tid -> (body_emb, timestamp)
        self._emb_cache: dict[int, tuple[np.ndarray, float]] = {}
        # Color histogram cache: local_tid -> (hist, timestamp)
        self._color_cache: dict[int, tuple[np.ndarray, float]] = {}
        # Face cache: local_tid -> (name, conf, timestamp) — tried once
        self._face_cache: dict[int, tuple[str, float, float]] = {}
        # Last known bboxes for click targeting: local_tid -> (x1,y1,x2,y2)
        self.last_bboxes: dict[int, tuple[int, int, int, int]] = {}

        self.person_count = 0
        self.fps = 0.0
        self._last_t = time.time()

        # Adaptive gallery enrichment (background thread)
        # Queue items: (crop_bgr, gid, zone_str)
        self._snap_queue: queue.Queue = queue.Queue(maxsize=30)
        self._snap_last: dict[int, float] = {}   # gid → last capture timestamp
        self._snap_thread = threading.Thread(
            target=self._snapshot_worker, name=f"snap-{cam_name}", daemon=True)
        self._snap_thread.start()

    def process(self, frame: np.ndarray) -> np.ndarray:
        """Run detection + tracking + cached Re-ID. Returns annotated frame."""
        now = time.time()
        dt = now - self._last_t
        self._last_t = now
        if dt > 0:
            self.fps = self.fps * 0.8 + (1.0 / dt) * 0.2

        # YOLO
        results = self._model.predict(
            frame, imgsz=config.INFER_IMGSZ, conf=config.CONFIDENCE,
            classes=[0], verbose=False,
        )
        detections = sv.Detections.from_ultralytics(results[0])
        detections = self._tracker.update_with_detections(detections)

        # Filter tiny detections
        if len(detections) > 0:
            areas = (detections.xyxy[:, 2] - detections.xyxy[:, 0]) * \
                    (detections.xyxy[:, 3] - detections.xyxy[:, 1])
            keep = areas >= MIN_BBOX_AREA
            detections = detections[keep]

        self.person_count = len(detections)
        if len(detections) == 0:
            return self._draw_hud(frame)

        # ── Body embeddings (cached — only extract for new/stale tracks) ─────
        tids_needing_emb = []
        indices_needing_emb = []

        for i in range(len(detections)):
            tid = int(detections.tracker_id[i]) if detections.tracker_id is not None else None
            if tid is None:
                continue
            cached = self._emb_cache.get(tid)
            if cached is None or (now - cached[1]) > EMB_REFRESH_INTERVAL:
                tids_needing_emb.append(tid)
                indices_needing_emb.append(i)

        # Batch extract only the ones that need it
        if indices_needing_emb:
            boxes = detections.xyxy[indices_needing_emb]
            new_embs = self._body_reid.extract_batch(frame, boxes)
            for tid, emb in zip(tids_needing_emb, new_embs):
                if emb is not None:
                    self._emb_cache[tid] = (emb, now)

        # ── Color histograms (CPU, cheap — extract alongside body embeddings) ─
        for i in range(len(detections)):
            tid = int(detections.tracker_id[i]) if detections.tracker_id is not None else None
            if tid is None:
                continue
            cached_c = self._color_cache.get(tid)
            if cached_c is None or (now - cached_c[1]) > EMB_REFRESH_INTERVAL:
                hist = color_matcher.extract(frame, detections.xyxy[i])
                if hist is not None:
                    self._color_cache[tid] = (hist, now)

        # ── Face recognition (cached — try once per track, retry after 5s) ───
        face_results: dict[int, tuple[str, float]] = {}
        if self._recognizer is not None:
            face_needed = False
            for i in range(len(detections)):
                tid = int(detections.tracker_id[i]) if detections.tracker_id is not None else None
                if tid is None:
                    continue
                cached_face = self._face_cache.get(tid)
                if cached_face is None or (cached_face[0] == "unknown" and now - cached_face[2] > FACE_RETRY_INTERVAL):
                    face_needed = True
                    break

            if face_needed:
                with self._recog_lock:
                    name, conf = self._recognizer.identify(frame)
                    if name != "unknown":
                        # Assign to largest detection (most likely the main person)
                        areas = (detections.xyxy[:, 2] - detections.xyxy[:, 0]) * \
                                (detections.xyxy[:, 3] - detections.xyxy[:, 1])
                        best_i = int(np.argmax(areas))
                        tid = int(detections.tracker_id[best_i]) if detections.tracker_id is not None else None
                        if tid is not None:
                            face_results[tid] = (name, conf)
                            self._face_cache[tid] = (name, conf, now)
                    else:
                        # Mark all uncached tracks as "tried"
                        for i in range(len(detections)):
                            tid = int(detections.tracker_id[i]) if detections.tracker_id is not None else None
                            if tid and tid not in self._face_cache:
                                self._face_cache[tid] = ("unknown", 0.0, now)
            else:
                # Use cached face results
                for i in range(len(detections)):
                    tid = int(detections.tracker_id[i]) if detections.tracker_id is not None else None
                    if tid and tid in self._face_cache:
                        n, c, _ = self._face_cache[tid]
                        if n != "unknown":
                            face_results[tid] = (n, c)

        # ── Determine processing order ────────────────────────────────────────
        # Critical for target accuracy: if two new people appear on the same
        # camera, the one who best matches the target MUST be processed first.
        # Otherwise a worse match steals the target assignment and the real
        # target gets blocked by _is_active_on_camera.
        #
        # Order: 1) already-mapped tracks (ByteTrack continuity — Step 1 path)
        #        2) new tracks sorted by target score DESCENDING (best first)
        already_mapped_idx = []
        new_track_idx = []
        for i in range(len(detections)):
            tid = int(detections.tracker_id[i]) if detections.tracker_id is not None else None
            if tid is None:
                continue
            key = (self.cam_name, tid)
            if self._global.get_identity(self.cam_name, tid) is not None:
                already_mapped_idx.append(i)
            else:
                new_track_idx.append(i)

        # Sort new tracks: highest target score first
        if self._global.has_target() and new_track_idx:
            def _target_priority(idx):
                t = int(detections.tracker_id[idx])
                be = self._emb_cache.get(t, (None,))[0]
                ch = self._color_cache.get(t, (None,))[0]
                if be is not None:
                    return -self._global.target_fused_score_safe(be, ch)
                return 0.0
            new_track_idx.sort(key=_target_priority)

        processing_order = already_mapped_idx + new_track_idx

        # ── Global matching + draw ───────────────────────────────────────────
        annotated = frame.copy()
        self.last_bboxes.clear()
        identity_map: dict[int, object] = {}   # tid -> GlobalIdentity (for draw pass)

        for i in processing_order:
            tid = int(detections.tracker_id[i])
            x1, y1, x2, y2 = map(int, detections.xyxy[i])
            self.last_bboxes[tid] = (x1, y1, x2, y2)

            body_emb   = self._emb_cache.get(tid, (None,))[0]
            color_hist = self._color_cache.get(tid, (None,))[0]
            face_name  = face_results.get(tid, (None, 0.0))[0]
            face_conf  = face_results.get(tid, (None, 0.0))[1]

            identity = self._global.match_or_create(
                cam_name=self.cam_name, local_tid=tid,
                body_emb=body_emb, color_hist=color_hist,
                face_name=face_name, face_conf=face_conf,
                bbox=(x1, y1, x2, y2),
            )
            identity_map[tid] = identity

        # ── Draw pass (original detection order for consistent rendering) ────
        for i in range(len(detections)):
            tid = int(detections.tracker_id[i]) if detections.tracker_id is not None else None
            if tid is None or tid not in identity_map:
                continue

            identity = identity_map[tid]
            x1, y1, x2, y2 = map(int, detections.xyxy[i])
            body_emb   = self._emb_cache.get(tid, (None,))[0]
            color_hist = self._color_cache.get(tid, (None,))[0]

            # Live diagnostic scores
            diag_body = 0.0
            diag_color = 0.0
            if body_emb is not None and identity.body_embs:
                diag_body = self._global.gallery_score_safe(body_emb, identity)
            if color_hist is not None:
                avg_ch = identity.avg_color_hist()
                if avg_ch is not None:
                    diag_color = color_matcher.similarity(color_hist, avg_ch)

            if identity.is_target:
                color = (0, 0, 255)
                thickness = 3
                score_pct = f"{identity.target_score:.0%}" if identity.target_score > 0 else ""
                gallery_sz = len(identity.body_embs)
                if identity.name:
                    label = f"{identity.name} ({identity.face_conf:.0%})  [{score_pct}]"
                else:
                    label = f"TARGET  [{score_pct}]" if score_pct else "TARGET"
                cv2.rectangle(annotated, (x1, y2 - 18), (x2, y2), (0, 0, 200), -1)
                cv2.putText(annotated, f"TARGET g:{gallery_sz}",
                            (x1 + 2, y2 - 4),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.38, (255, 255, 255), 1, cv2.LINE_AA)
                # Enqueue quality-gated snapshot for background gallery enrichment
                self._maybe_enqueue_snapshot(frame, x1, y1, x2, y2,
                                              identity.global_id, now)
            else:
                color = self._id_color(identity.global_id)
                thickness = 2
                if identity.name:
                    label = f"{identity.name} ({identity.face_conf:.0%})"
                else:
                    label = f"G{identity.global_id}"

            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, thickness)

            cams_seen = list(identity.last_seen.keys())
            if len(cams_seen) > 1:
                label += f" [{len(cams_seen)} cams]"

            cv2.putText(annotated, label, (x1, max(y1 - 6, 12)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.40, color, 1, cv2.LINE_AA)
            diag = f"b:{diag_body:.2f} c:{diag_color:.2f} g:{len(identity.body_embs)}"
            cv2.putText(annotated, diag, (x1, min(y2 + 14, annotated.shape[0] - 4)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.32, (180, 180, 180), 1, cv2.LINE_AA)

        # Clean stale caches
        active_tids = set()
        if detections.tracker_id is not None:
            active_tids = {int(t) for t in detections.tracker_id}
        self._emb_cache   = {k: v for k, v in self._emb_cache.items()   if k in active_tids}
        self._color_cache = {k: v for k, v in self._color_cache.items() if k in active_tids}
        self._face_cache  = {k: v for k, v in self._face_cache.items()  if k in active_tids}

        return self._draw_hud(annotated)

    # ── Adaptive gallery enrichment ──────────────────────────────────────────

    def _snapshot_worker(self) -> None:
        """
        Background thread: pops target crops from the queue, extracts a fresh
        body embedding + color histogram at full quality, and pushes both into
        the GlobalTracker gallery via enrich_gallery().

        Runs independently of the main inference loop — no FPS impact.
        The queue is capped at 30 items; if inference is faster than we can
        process, oldest items are silently dropped (put_nowait in caller).
        """
        while True:
            try:
                crop, gid, zone = self._snap_queue.get(timeout=1.0)
            except queue.Empty:
                continue

            emb = self._body_reid.extract_crop(crop)
            if emb is None:
                continue

            hist = color_matcher.extract_from_crop(crop)
            added = self._global.enrich_gallery(gid, emb, hist, zone)
            if added:
                total = self._global.get_gallery_size(gid)
                print(f"[ENRICH] G{gid} zone={zone} gallery={total}")

    def _maybe_enqueue_snapshot(self, frame: np.ndarray,
                                 x1: int, y1: int, x2: int, y2: int,
                                 gid: int, now: float) -> None:
        """
        Quality-gate + rate-limit check before queueing a target crop for
        background enrichment.

        Quality requirements:
          - Minimum area: ENRICH_MIN_AREA (larger than detection filter)
          - Not clipped at frame edge (> 5% margin each side)
          - Sharpness: Laplacian variance of the crop > ENRICH_SHARPNESS
          - Rate limit: ENRICH_ACTIVE_RATE during first 30s, ENRICH_IDLE_RATE after

        Zone classification (left/center/right) based on bbox centre relative
        to frame width — used by GlobalTracker for viewpoint-diverse eviction.
        """
        area = (x2 - x1) * (y2 - y1)
        if area < ENRICH_MIN_AREA:
            return

        fh, fw = frame.shape[:2]
        margin_x = fw * 0.05
        if x1 < margin_x or x2 > fw - margin_x:
            return  # person clipped at side — embedding will be asymmetric

        # Rate limit — read target_last_seen without lock (float read is atomic in CPython)
        target_set_time = self._global._target_last_seen
        elapsed_since_start = now - target_set_time
        rate = ENRICH_ACTIVE_RATE if elapsed_since_start < ENRICH_ACTIVE_WINDOW else ENRICH_IDLE_RATE
        last = self._snap_last.get(gid, 0.0)
        if now - last < rate:
            return

        # Sharpness check (fast CPU op — single channel Laplacian)
        crop_bgr = frame[max(0, y1):min(fh, y2), max(0, x1):min(fw, x2)]
        if crop_bgr.size == 0:
            return
        gray = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY)
        sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        if sharpness < ENRICH_SHARPNESS:
            return  # blurry — bad embedding

        # Zone classification
        cx = (x1 + x2) / 2
        if cx < fw * 0.33:
            zone = "left"
        elif cx < fw * 0.67:
            zone = "center"
        else:
            zone = "right"

        self._snap_last[gid] = now
        try:
            self._snap_queue.put_nowait((crop_bgr.copy(), gid, zone))
        except queue.Full:
            pass  # queue full — skip, next frame will try again

    def _draw_hud(self, frame: np.ndarray) -> np.ndarray:
        h, w = frame.shape[:2]
        cv2.rectangle(frame, (0, 0), (w, 22), (20, 20, 20), -1)
        cv2.putText(frame,
                    f"{self.cam_name}  persons:{self.person_count}  {self.fps:.1f}FPS",
                    (5, 15), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 230, 120), 1, cv2.LINE_AA)
        return frame

    def _id_color(self, gid: int) -> tuple:
        colors = [
            (0, 255, 255), (255, 100, 100), (100, 255, 100), (255, 150, 50),
            (150, 100, 255), (100, 255, 255), (255, 255, 100), (200, 150, 255),
        ]
        return colors[gid % len(colors)]


class MultiCameraEngine:
    """Manages all cameras + shared global tracker."""

    def __init__(self):
        print("[AI]  Loading YOLO...")
        pt_path = os.path.join(_HERE, config.PT_MODEL)
        if not os.path.exists(pt_path):
            pt_path = os.path.join(_POC1, config.PT_MODEL)
        self._model = YOLO(pt_path)
        # Warm up: run one dummy prediction in the main thread to trigger predictor
        # initialization and batchnorm fusing BEFORE camera threads start.
        # Without this, multiple threads call predict() simultaneously on first use,
        # both enter setup_model() at the same time, and the concurrent fuse() call
        # causes "Conv has no attribute bn" as one thread deletes it mid-iteration.
        _dummy = np.zeros((config.FRAME_H, config.FRAME_W, 3), dtype=np.uint8)
        self._model.predict(_dummy, imgsz=config.INFER_IMGSZ, conf=config.CONFIDENCE,
                            classes=[0], verbose=False)
        print("[AI]  YOLO ready.")

        print("[AI]  Loading OSNet body Re-ID...")
        self._body_reid = BodyReID(device=config.INFERENCE_DEVICE)

        self._recognizer = None
        try:
            from recognizer import Recognizer
            self._recognizer = Recognizer()
            print(f"[AI]  Face recognizer loaded. Enrolled: {list(self._recognizer.db.keys())}")
        except Exception as e:
            print(f"[AI]  Face recognizer not available: {e}")

        self._global = GlobalTracker()
        self._recog_lock = threading.Lock()

        self._engines: dict[str, CameraEngine] = {}
        for cam_name in config.CAMERAS:
            self._engines[cam_name] = CameraEngine(
                cam_name=cam_name, model=self._model, body_reid=self._body_reid,
                global_tracker=self._global, recognizer=self._recognizer,
                recog_lock=self._recog_lock,
            )

        self._display_frames: dict[str, np.ndarray] = {}
        self._lock = threading.Lock()

    # ── Target from image ────────────────────────────────────────────────────

    def set_target_from_image(self, image_path: str) -> None:
        img = cv2.imread(image_path)
        if img is None:
            print(f"[TARGET] Cannot read image: {image_path}")
            return

        results = self._model.predict(img, imgsz=config.INFER_IMGSZ,
                                       conf=config.CONFIDENCE, classes=[0], verbose=False)
        dets = sv.Detections.from_ultralytics(results[0])
        if len(dets) == 0:
            print("[TARGET] No person detected in reference image.")
            return

        areas = (dets.xyxy[:, 2] - dets.xyxy[:, 0]) * (dets.xyxy[:, 3] - dets.xyxy[:, 1])
        best_i = int(np.argmax(areas))
        body_emb   = self._body_reid.extract(img, dets.xyxy[best_i])
        color_hist = color_matcher.extract(img, dets.xyxy[best_i])
        if body_emb is None:
            print("[TARGET] Body crop too small.")
            return

        self._global.set_target_from_embedding(body_emb, color_hist)
        print(f"[TARGET] Body + color reference extracted from {image_path}")

    # ── Target from click ────────────────────────────────────────────────────

    def select_target_at(self, click_x: int, click_y: int) -> None:
        """Click on a person to mark as target. Works on the combined display."""
        cam_names = list(config.CAMERAS.keys())
        cam_idx = click_x // config.FRAME_W
        if cam_idx >= len(cam_names):
            return

        cam_name = cam_names[cam_idx]
        local_x = click_x - cam_idx * config.FRAME_W
        local_y = click_y

        engine = self._engines.get(cam_name)
        if engine is None:
            return

        # Find which bbox contains the click point
        for tid, (x1, y1, x2, y2) in engine.last_bboxes.items():
            if x1 <= local_x <= x2 and y1 <= local_y <= y2:
                identity = self._global.get_identity(cam_name, tid)
                if identity:
                    self._global.set_target_from_gid(identity.global_id)
                    return

        print("[TARGET] No person at click position.")

    def clear_target(self) -> None:
        self._global.clear_target()

    # ── Frame processing ─────────────────────────────────────────────────────

    def process_frame(self, cam_name: str, frame: np.ndarray) -> None:
        engine = self._engines.get(cam_name)
        if engine is None:
            return
        annotated = engine.process(frame)
        with self._lock:
            self._display_frames[cam_name] = annotated
        self._global.cleanup()

    def get_combined_display(self) -> np.ndarray | None:
        with self._lock:
            frames = dict(self._display_frames)
        if not frames:
            return None

        ordered = []
        for cam_name in config.CAMERAS:
            if cam_name in frames:
                ordered.append(frames[cam_name])
            else:
                ph = np.zeros((config.FRAME_H, config.FRAME_W, 3), dtype=np.uint8)
                cv2.putText(ph, f"{cam_name}: waiting...", (10, config.FRAME_H // 2),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)
                ordered.append(ph)
        return np.hstack(ordered)

    def print_summary(self) -> None:
        identities = self._global.all_identities()
        print("\n" + "=" * 60)
        print("  CROSS-CAMERA TRACKING SUMMARY")
        print("-" * 60)
        print(f"  Total unique persons tracked: {len(identities)}")
        print("-" * 60)

        for identity in identities:
            name = identity.name or "Unknown"
            cams = list(identity.last_seen.keys())
            n = len(identity.appearances)
            tag = ""
            if identity.is_target:
                tag = " *** TARGET ***"
            elif identity.name:
                tag = " [FACE ID]"
            print(f"  G{identity.global_id:3d}  {name:<15s}  "
                  f"cameras: {', '.join(cams):<25s}  "
                  f"appearances: {n}{tag}")
        print("=" * 60 + "\n")
