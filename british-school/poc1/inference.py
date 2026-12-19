"""
inference.py — InferenceEngine
Single responsibility: consume raw frames, produce annotated display frames + counts.

TRT startup flow:
  .engine exists?  YES → load engine         → runtime="tensorrt"
                   NO  → TRT available?
                             YES → export()   → load engine → runtime="tensorrt"
                                 → export fails → warn    → load .pt → runtime="cuda"
                             NO  → warn                   → load .pt → runtime="cuda"

Threading:
  Inference runs in a background daemon thread.
  get_display_frame() / get_counts() / reset_counts() are safe from any thread.
  cv2.imshow() stays in app.py main() — this class never calls it.

Counting:
  ByteTrack assigns persistent track IDs across frames.
  LineZone counts how many tracks cross the horizontal midline in each direction.
  Both tracker AND line_zone must reinitialise on R-reset — LineZone holds its own
  per-track crossing state independently of ByteTrack.
"""

import os
import queue
import threading
import time

import cv2
import numpy as np
import supervision as sv
from ultralytics import YOLO

import config
from attendance import AttendanceLogger
from frame_buffer import FrameBuffer
from recognizer import Recognizer

# Resolve model paths relative to this file's directory so the app works
# regardless of which directory it's launched from.
_HERE = os.path.dirname(os.path.abspath(__file__))


# ── TRT availability check ────────────────────────────────────────────────────
# bare `import tensorrt` is insufficient on Windows — DLL version mismatches can
# cause import to succeed but the runtime to be broken. Instantiating trt.Builder
# is the minimal real validation (research.md §1).

def _trt_available() -> bool:
    try:
        import tensorrt as trt  # noqa: PLC0415
        _ = trt.Builder(trt.Logger(trt.Logger.WARNING))
        return True
    except Exception:
        return False


class InferenceEngine:

    def __init__(self) -> None:
        self._reader = None
        self._display_frame: np.ndarray | None = None
        self._lock = threading.Lock()
        self._running = False
        self._thread: threading.Thread | None = None

        self._count_in  = 0
        self._count_out = 0

        # ByteTrack + LineZone — initialised here and on every R-reset
        self._init_tracker_and_zone()

        self._model, self._runtime = self._load_model()
        print(f"[AI]  Model ready. Runtime: {self._runtime}")

        # ── Attendance: frame buffer + async recognition ───────────────────────
        self._frame_buffer  = FrameBuffer(maxlen=10)
        self._recog_queue: queue.Queue = queue.Queue(maxsize=20)

        # Two-level name store — survives track ID changes:
        #   _id_cache:  name  -> (conf, timestamp)   keyed by identity
        #   _tid_names: tid   -> name                keyed by current track ID
        self._id_cache:  dict[str, tuple[float, float]] = {}
        self._tid_names: dict[int,  str]                = {}
        self._names_lock = threading.Lock()

        # Fired track_ids — prevent re-queuing the same track
        self._fired: set[int] = set()

        # Session stats — {name: {"seen": n, "logged": n, "dedup": n}}
        self._stats: dict[str, dict[str, int]] = {}
        self._unknown_count = 0
        self._session_start = time.time()

        # First-seen timestamp per track_id
        self._track_first_seen: dict[int, float] = {}

        print("[AI]  Loading face recognizer...")
        self._recognizer = Recognizer()
        print(f"[AI]  Recognizer ready. Enrolled: {list(self._recognizer.db.keys())}")
        self._attendance = AttendanceLogger()

        # Flash state — set by recognition thread, read by display
        self._flash_name:  str   = ""
        self._flash_until: float = 0.0

        self._recog_thread = threading.Thread(
            target=self._recognition_worker, daemon=True, name="recognition"
        )
        self._recog_thread.start()

    # ── Public API ─────────────────────────────────────────────────────────────

    def set_reader(self, reader) -> None:
        self._reader = reader

    def start(self) -> None:
        self._running = True
        self._thread = threading.Thread(
            target=self._run, daemon=True, name="inference"
        )
        self._thread.start()

    def stop(self) -> None:
        self._running = False

    def print_summary(self) -> None:
        elapsed = int(time.time() - self._session_start)
        mm, ss  = divmod(elapsed, 60)
        hh, mm  = divmod(mm, 60)
        duration = f"{hh:02d}:{mm:02d}:{ss:02d}"

        bar = "=" * 52
        thin = "-" * 52
        print(f"\n{bar}")
        print(f"  SESSION SUMMARY   ({duration})")
        print(thin)

        if self._stats:
            print(f"  {'PERSON':<18} {'SEEN':>6} {'LOGGED':>8} {'DEDUP':>7}")
            print(thin)
            for name, s in sorted(self._stats.items()):
                logged_mark = " <-- attendance taken" if s["logged"] > 0 else ""
                print(
                    f"  {name:<18} {s['seen']:>6}x {s['logged']:>7}x {s['dedup']:>6}x"
                    f"{logged_mark}"
                )
        else:
            print("  No known persons recognized this session.")

        print(thin)
        if self._unknown_count:
            print(f"  Unknown faces seen: {self._unknown_count}x  (never logged)")
        else:
            print("  Unknown faces seen: 0")

        print(thin)
        logged_rows = self._attendance.recent(limit=50)
        today = time.strftime("%Y-%m-%d")
        session_rows = [r for r in logged_rows if r["timestamp"].startswith(today)]
        print(f"  ATTENDANCE WRITTEN TO DB TODAY ({len(session_rows)} record(s))")
        if session_rows:
            print(thin)
            for r in reversed(session_rows):
                print(f"  [{r['id']:>3}] {r['name']:<18} conf={r['confidence']:.2f}   {r['timestamp']}")
        print(f"{bar}\n")

    def get_display_frame(self) -> np.ndarray | None:
        with self._lock:
            return self._display_frame

    def reset_counts(self) -> None:
        """Reset IN/OUT counters + reinit tracker and line zone. Called on R keypress."""
        self._count_in  = 0
        self._count_out = 0
        # Both must reinit — LineZone holds per-track crossing state independent of ByteTrack
        self._init_tracker_and_zone()
        self._frame_buffer = FrameBuffer(maxlen=10)
        with self._names_lock:
            self._id_cache.clear()
            self._tid_names.clear()
        self._fired.clear()
        self._track_first_seen.clear()

    def get_counts(self) -> dict:
        return {
            "in":      self._count_in,
            "out":     self._count_out,
            "runtime": self._runtime,
        }

    # ── Tracker + Line Zone ───────────────────────────────────────────────────

    def _init_tracker_and_zone(self) -> None:
        """Create fresh ByteTrack and LineZone instances. Called at init and on reset."""
        line_x = int(config.FRAME_W * config.LINE_X_NORM)
        self._tracker   = sv.ByteTrack(lost_track_buffer=config.TRACK_BUFFER)
        self._line_zone = sv.LineZone(
            start=sv.Point(line_x, 0),
            end=sv.Point(line_x, config.FRAME_H),
        )

    # ── Model loading ──────────────────────────────────────────────────────────

    def _load_model(self) -> tuple[YOLO, str]:
        engine_path = os.path.join(_HERE, config.ENGINE_MODEL)
        pt_path     = os.path.join(_HERE, config.PT_MODEL)

        if os.path.exists(engine_path):
            print(f"[TRT] Loading cached engine: {engine_path}")
            return YOLO(engine_path), "tensorrt"

        if _trt_available():
            print("[TRT] TensorRT available. Compiling engine (~2 min on first run)...")
            try:
                YOLO(pt_path).export(
                    format="engine",
                    half=True,
                    imgsz=config.INFER_IMGSZ,
                    device=config.INFERENCE_DEVICE,   # must be int 0, not "cuda"
                )
                print(f"[TRT] Engine saved to: {engine_path}")
                return YOLO(engine_path), "tensorrt"
            except Exception as exc:
                print(f"[WARN] TRT export failed: {exc} — falling back to CUDA")
                return YOLO(pt_path), "cuda"

        print("[WARN] TensorRT not available — falling back to CUDA inference")
        return YOLO(pt_path), "cuda"

    # ── Recognition worker (background thread) ────────────────────────────────

    def _recognition_worker(self) -> None:
        """
        Sleeps until a crossing event arrives in the queue.
        Runs face recognition async — never blocks the inference/display loop.
        """
        while True:
            try:
                frame, track_id, direction = self._recog_queue.get(timeout=1.0)
            except queue.Empty:
                continue

            t0   = time.time()
            name, conf = self._recognizer.identify(frame)
            ms   = (time.time() - t0) * 1000

            if name != "unknown":
                with self._names_lock:
                    self._id_cache[name]       = (conf, time.time())
                    self._tid_names[track_id]  = name

                logged = self._attendance.log(name, conf)
                tag    = "LOGGED" if logged else "dedup"
                if logged:
                    self._flash_name  = name
                    self._flash_until = time.time() + 2.0

                s = self._stats.setdefault(name, {"seen": 0, "logged": 0, "dedup": 0})
                s["seen"] += 1
                s["logged" if logged else "dedup"] += 1

                print(
                    f"[RECOG] [{direction}] {name}  "
                    f"conf={conf:.3f}  {ms:.0f}ms  track#{track_id}  [{tag}]"
                )
            else:
                self._unknown_count += 1
                print(
                    f"[RECOG] [{direction}] unknown  "
                    f"score={conf:.3f}  {ms:.0f}ms  track#{track_id}"
                )

            self._recog_queue.task_done()

    # ── Inference loop ─────────────────────────────────────────────────────────

    def _run(self) -> None:
        fps_count  = 0
        fps_t0     = time.time()
        last_t     = time.time()
        inst_fps   = 0.0

        while self._running:
            if self._reader is None:
                time.sleep(0.01)
                continue

            frame = self._reader.get_frame()

            if frame is None:
                self._set_reconnecting_placeholder()
                time.sleep(0.05)
                continue

            # Instantaneous FPS — EMA over frames for smooth display
            now     = time.time()
            dt      = now - last_t
            last_t  = now
            if dt > 0:
                inst_fps = inst_fps * 0.8 + (1.0 / dt) * 0.2

            annotated  = self._infer_and_annotate(frame, inst_fps)
            fps_count += 1

            with self._lock:
                self._display_frame = annotated

            # Log inference FPS every 5 s
            if now - fps_t0 >= 5.0:
                fps = fps_count / (now - fps_t0)
                print(
                    f"[AI]  {fps:.1f} inference fps  "
                    f"IN:{self._count_in}  OUT:{self._count_out}  "
                    f"runtime:{self._runtime}"
                )
                fps_count = 0
                fps_t0    = now

    def _infer_and_annotate(self, frame: np.ndarray, fps: float = 0.0) -> np.ndarray:
        """Run YOLO → ByteTrack → LineZone → draw HUD. Returns annotated frame."""
        half = (self._runtime == "tensorrt")

        results = self._model.predict(
            frame,
            imgsz=config.INFER_IMGSZ,
            conf=config.CONFIDENCE,
            classes=[0],            # person only
            half=half,
            verbose=False,
        )

        annotated = frame.copy()
        h, w      = annotated.shape[:2]
        line_x    = int(w * config.LINE_X_NORM)

        # ── Detections → ByteTrack → LineZone ────────────────────────────────
        detections = sv.Detections.from_ultralytics(results[0])
        detections = self._tracker.update_with_detections(detections)

        crossed_in, crossed_out = self._line_zone.trigger(detections)
        self._count_in  += int(crossed_in.sum())
        self._count_out += int(crossed_out.sum())

        person_count = len(detections)

        # ── Frame buffer + time-in-frame → recognition queue ─────────────────
        # Trigger: track visible for RECOG_DELAY seconds → fire recognition once.
        # Better than line-crossing for face-level cameras where bbox y stays fixed.
        RECOG_DELAY = 1.0   # seconds in frame before recognition fires

        now = time.time()
        active_tids = set()

        for i in range(len(detections)):
            tid = int(detections.tracker_id[i]) if detections.tracker_id is not None else None
            if tid is None:
                continue
            active_tids.add(tid)

            # Push the FULL FRAME per track (YuNet needs full context to find face)
            self._frame_buffer.push(tid, frame)

            # Track first-seen time
            if tid not in self._track_first_seen:
                self._track_first_seen[tid] = now

            # Fire recognition after RECOG_DELAY seconds, once per track
            elapsed = now - self._track_first_seen[tid]
            if elapsed >= RECOG_DELAY and tid not in self._fired:
                self._fired.add(tid)
                best_frame = self._frame_buffer.best(tid)
                if best_frame is not None and not self._recog_queue.full():
                    self._recog_queue.put((best_frame, tid, "IN"))

        # ── Build display name map: tid → label ──────────────────────────────
        # Use identity cache (keyed by name) so names survive track ID changes.
        with self._names_lock:
            id_cache  = dict(self._id_cache)    # name -> (conf, ts)
            tid_names = dict(self._tid_names)   # tid  -> name

        # Assign cached names to active tracks that don't have a direct mapping
        display_names: dict[int, tuple[str, float]] = {}
        for tid in active_tids:
            if tid in tid_names:
                name = tid_names[tid]
                if name in id_cache:
                    display_names[tid] = (name, id_cache[name][0])
            elif id_cache:
                # No direct mapping — assign most recent recognition if fresh (< 10s)
                best = max(id_cache.items(), key=lambda x: x[1][1])
                name, (conf, ts) = best
                if now - ts < 10.0:
                    display_names[tid] = (name, conf)
                    with self._names_lock:
                        self._tid_names[tid] = name

        # ── Draw bounding boxes + track IDs + recognised names ───────────────
        for i in range(len(detections)):
            x1, y1, x2, y2 = map(int, detections.xyxy[i])
            tid = int(detections.tracker_id[i]) if detections.tracker_id is not None else None

            center_x = (x1 + x2) // 2
            color    = (0, 255, 80) if center_x < line_x else (0, 140, 255)

            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)

            if tid is not None and tid in display_names:
                name, conf = display_names[tid]
                label = f"{name} {conf:.2f}"
                color = (0, 255, 255)   # yellow for recognised person
            else:
                label = f"#{tid}" if tid is not None else "?"

            cv2.putText(
                annotated, label,
                (x1, max(y1 - 4, 10)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.38, color, 1, cv2.LINE_AA,
            )

        # ── Counting line ─────────────────────────────────────────────────────
        cv2.line(annotated, (line_x, 0), (line_x, h), (0, 220, 220), 1)

        # ── Attendance recorded flash (2 seconds) ─────────────────────────────
        if time.time() < self._flash_until:
            flash_text = f"RECORDED: {self._flash_name}"
            (tw, th), _ = cv2.getTextSize(flash_text, cv2.FONT_HERSHEY_SIMPLEX, 0.9, 2)
            tx = (w - tw) // 2
            ty = h // 2
            cv2.rectangle(annotated, (tx - 12, ty - th - 10), (tx + tw + 12, ty + 8), (0, 180, 0), -1)
            cv2.putText(
                annotated, flash_text,
                (tx, ty),
                cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2, cv2.LINE_AA,
            )

        # ── Top HUD: camera + runtime + instantaneous count ───────────────────
        cv2.rectangle(annotated, (0, 0), (w, 22), (20, 20, 20), -1)
        cv2.putText(
            annotated,
            f"Camera 07  [{self._runtime.upper()}]  persons: {person_count}  {fps:.1f} FPS",
            (5, 15),
            cv2.FONT_HERSHEY_SIMPLEX, 0.48, (0, 230, 120), 1, cv2.LINE_AA,
        )

        # ── Bottom HUD: cumulative IN/OUT counts ──────────────────────────────
        cv2.rectangle(annotated, (0, h - 22), (w, h), (20, 20, 20), -1)
        cv2.putText(
            annotated,
            f"IN: {self._count_in}   OUT: {self._count_out}   [R]=reset  [Q]=quit",
            (5, h - 6),
            cv2.FONT_HERSHEY_SIMPLEX, 0.38, (0, 220, 220), 1, cv2.LINE_AA,
        )

        return annotated

    def _set_reconnecting_placeholder(self) -> None:
        """Black frame with status text — shown while reader has no frame."""
        ph   = np.zeros((config.FRAME_H, config.FRAME_W, 3), dtype=np.uint8)
        if isinstance(config.RTSP_URL, str):
            host = config.RTSP_URL.split("@")[-1].split("/")[0]
        else:
            host = f"webcam:{config.RTSP_URL}"
        cv2.putText(
            ph,
            f"Reconnecting...  {host}",
            (10, config.FRAME_H // 2),
            cv2.FONT_HERSHEY_SIMPLEX, 0.4, (200, 200, 200), 1, cv2.LINE_AA,
        )
        # Preserve IN/OUT counts in the bottom bar even during reconnect
        cv2.rectangle(ph, (0, config.FRAME_H - 22), (config.FRAME_W, config.FRAME_H), (20, 20, 20), -1)
        cv2.putText(
            ph,
            f"IN: {self._count_in}   OUT: {self._count_out}",
            (5, config.FRAME_H - 6),
            cv2.FONT_HERSHEY_SIMPLEX, 0.38, (0, 220, 220), 1, cv2.LINE_AA,
        )
        with self._lock:
            self._display_frame = ph
