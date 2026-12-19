"""
Dual-camera fight detector — pose-based, TensorRT FP16.

Replaces the old "% of pixels moving inside a pair bbox" heuristic, which
was pose-blind and triggered on hugs, camera shake, and people walking
past each other. The new pipeline:

  1. YOLOv8s-pose (TRT FP16) returns 17 keypoints per person + ByteTrack
     IDs for stable identity across frames.
  2. Per-track keypoint history powers three fight signals:
       - STRIKE   : a wrist's velocity is high AND the wrist is within
                    striking distance of another track's head/torso.
       - GRAPPLE  : two tracks have several keypoints near each other
                    (interlocked limbs).
       - FALL     : a track's spine flips from vertical to horizontal
                    quickly (someone going down).
  3. Each signal contributes to a per-track evidence score. Once a track
     crosses EV_FLAG_SCORE it's flagged (red box) and stays flagged for
     a hold window — so brief misses (e.g. one frame where pose fails
     during chaotic motion) don't drop the alert. Same TrackEvidence
     pattern as the weapon and item-search features.

Custom-model mode (`models/fight_model.pt` present) bypasses all of the
above and treats the YOLO output as direct fight detections — same
convention as the weapon detector's custom-model path.

Controls:
    S  -> save snapshot of the current view
    Q  -> quit
"""

import os
# Low-latency RTSP flags (must be set before cv2 instantiates a capture).
os.environ.setdefault(
    "OPENCV_FFMPEG_CAPTURE_OPTIONS",
    "rtsp_transport;tcp|fflags;nobuffer|flags;low_delay|"
    "max_delay;500000|reorder_queue_size;0",
)

import sys
import time
import threading
import cv2
import numpy as np
import torch
from ultralytics import YOLO

from dual_camera_viewer import CameraConfigGUI
from dual_camera_tracker_osnet import FrameGrabber

try:
    import winsound
    HAVE_BEEP = True
except ImportError:
    HAVE_BEEP = False


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(SCRIPT_DIR, "models")
OUTPUT_DIR = os.path.join(SCRIPT_DIR, "output")
EVIDENCE_DIR = os.path.join(OUTPUT_DIR, "fight_alerts")

# ---- model paths ----
INFER_IMGSZ = 640
POSE_PT = os.path.join(MODELS_DIR, "yolov8s-pose.pt")
POSE_ENGINE = os.path.join(MODELS_DIR, f"yolov8s-pose-{INFER_IMGSZ}.engine")
CUSTOM_FIGHT_MODEL = os.path.join(MODELS_DIR, "fight_model.pt")
CUSTOM_FIGHT_ENGINE = os.path.join(MODELS_DIR, "fight_model.engine")

CAM_W, CAM_H = 640, 480
STATUS_BAR_H = 32

# ---- detection ----
PERSON_CONF = 0.30          # ByteTrack handles short occlusions; lower
                            # threshold keeps partially visible people in
                            # the track during chaotic motion.
KP_CONF_MIN = 0.30          # ignore keypoints the model isn't confident about
CUSTOM_CONF = 0.45          # for the optional trained-fight-classifier path

# ---- COCO 17-keypoint indices ----
KP_NOSE = 0
KP_L_EYE, KP_R_EYE = 1, 2
KP_L_EAR, KP_R_EAR = 3, 4
KP_L_SHOULDER, KP_R_SHOULDER = 5, 6
KP_L_ELBOW,    KP_R_ELBOW    = 7, 8
KP_L_WRIST,    KP_R_WRIST    = 9, 10
KP_L_HIP,      KP_R_HIP      = 11, 12
KP_L_KNEE,     KP_R_KNEE     = 13, 14
KP_L_ANKLE,    KP_R_ANKLE    = 15, 16

WRIST_KPS = (KP_L_WRIST, KP_R_WRIST)
ANKLE_KPS = (KP_L_ANKLE, KP_R_ANKLE)
HEAD_TORSO_KPS = (KP_NOSE, KP_L_SHOULDER, KP_R_SHOULDER, KP_L_HIP, KP_R_HIP)

# Pose connections for skeleton drawing.
POSE_SKELETON = [
    (KP_L_SHOULDER, KP_R_SHOULDER), (KP_L_SHOULDER, KP_L_HIP),
    (KP_R_SHOULDER, KP_R_HIP), (KP_L_HIP, KP_R_HIP),
    (KP_L_SHOULDER, KP_L_ELBOW), (KP_L_ELBOW, KP_L_WRIST),
    (KP_R_SHOULDER, KP_R_ELBOW), (KP_R_ELBOW, KP_R_WRIST),
    (KP_L_HIP, KP_L_KNEE), (KP_L_KNEE, KP_L_ANKLE),
    (KP_R_HIP, KP_R_KNEE), (KP_R_KNEE, KP_R_ANKLE),
    (KP_L_EYE, KP_R_EYE), (KP_L_EYE, KP_NOSE), (KP_R_EYE, KP_NOSE),
]

# ---- fight signal thresholds ----
# Velocity is in pixels/frame. At 30 FPS on 640x480, a brisk arm swing
# crosses ~25-40 px between frames; a real punch is well above that. We
# keep thresholds combat-realistic so that walking-past + arm-swing
# doesn't fire.
WRIST_STRIKE_VEL = 50.0
ANKLE_KICK_VEL = 50.0
# Pixel radius around a victim's head/torso that counts as "in contact".
STRIKE_RADIUS = 80.0
KICK_RADIUS = 70.0
# Direction gate: a fast wrist only counts as a strike if its velocity
# vector is pointing TOWARD the victim's body (dot product of unit
# velocity and unit toward-vector >= this). This is what kills the
# common "walking next to someone with arms swinging parallel to their
# body" false positive. 1.0 = directly toward, 0 = perpendicular.
STRIKE_DIRECTION_DOT = 0.35    # ~70° cone toward the victim
KICK_DIRECTION_DOT = 0.20      # kicks can arc, so be more lenient
# Grapple = two tracks with N+ keypoint pairs closer than this AND at
# least one of those keypoints moving > GRAPPLE_MIN_KP_VEL px/frame.
# The motion gate is what keeps two friends sitting next to each other
# from being flagged: their keypoints overlap, but nothing is moving.
# A gentle hug/cuddle has slow, smooth limb movement (~10-18 px/frame);
# real grappling has jerky, rapid limb motion (>25 px/frame).
GRAPPLE_RADIUS = 50.0
GRAPPLE_KP_COUNT = 4
GRAPPLE_MIN_KP_VEL = 25.0
# Both tracks must be active (above IDLE_MOTION_THRESHOLD) for a grapple
# to count. Cuddling almost always has one stiller person; real fights
# have both jerking. Toggling this from "either" to "both" is the single
# biggest hug-vs-grapple killer.
GRAPPLE_BOTH_ACTIVE = True
# Jerk gate: at least one of the overlapping keypoints must show a sudden
# CHANGE in velocity (|v_t - v_{t-1}|) above this. Cuddles have smooth,
# nearly-constant limb motion (low jerk); fights are chaotic (high jerk).
GRAPPLE_MIN_JERK = 12.0
# Strike: the wrist must be at or above its same-side hip. A wrist
# hanging by the hip moving fast is walking arm-swing, not striking.
# This is THE walking-past killer.
STRIKE_REQUIRE_RAISED_ARM = True
# Sustained-pattern requirement at the evidence layer: a track only flags
# if it has accumulated >=N strike/kick hits within W seconds. Stops a
# single stray near-miss from ever triggering the alert.
SUSTAINED_STRIKE_HITS = 3
SUSTAINED_WINDOW_S = 2.0
# Fall: spine angle from vertical (degrees). >= FALL_SPINE_ANGLE counts
# as horizontal-ish. We additionally require that the same track's spine
# was UPRIGHT (<= FALL_UPRIGHT_THRESHOLD) within the last FALL_HISTORY_S
# seconds, otherwise the person was already seated/lying and this isn't
# a fall.
FALL_SPINE_ANGLE = 60.0
FALL_UPRIGHT_THRESHOLD = 30.0
FALL_HISTORY_S = 1.5

# Idle-track gate: a track whose visible keypoints average less than this
# many pixels of motion per frame is considered "still" — sitting, standing
# in line, slouched at a desk. We emit no fight signals for idle tracks.
IDLE_MOTION_THRESHOLD = 6.0

# ---- per-track evidence accumulator (same pattern as weapon/item) ----
EV_DECAY = 0.92             # slightly faster decay than weapon/item:
                            # we want fight alerts to clear quickly when
                            # the action stops, to keep guards' attention.
EV_FLAG_SCORE = 0.75            # ~3 strike-shaped hits to flag (was 2);
                                # raises the bar so a single accidental
                                # near-miss doesn't trigger the alert.
EV_DROP_SCORE = 0.04
EV_MAX_SCORE = 1.50
FLAG_HOLD_S = 2.0           # how long after the last hit a track stays red.

# Per-signal score gains (added to a track's evidence on a hit).
GAIN_STRIKE  = 0.35
GAIN_GRAPPLE = 0.20
GAIN_FALL    = 0.45         # falls are loud and unambiguous

ALERT_HOLD_S = 2.5
BEEP_COOLDOWN_S = 2.5
AUTO_SAVE_COOLDOWN_S = 4.0


def _has_cuda():
    try:
        return torch.cuda.is_available()
    except Exception:
        return False


def _ensure_engine(pt_path, engine_path, imgsz=INFER_IMGSZ, task="pose"):
    """If engine is missing but the .pt exists locally, build the engine
    once (FP16). Returns None if the .pt isn't on disk — callers must
    arrange the download themselves (see _ensure_pose_pt below). This
    intentionally does NOT trigger Ultralytics' auto-download, because
    that only works for the names on their CDN; trying to auto-download
    a user-trained model like fight_model.pt fails with FileNotFoundError."""
    if os.path.isfile(engine_path):
        return engine_path
    if not _has_cuda():
        return None
    if not os.path.isfile(pt_path):
        return None
    print(f"[trt] building engine from {os.path.basename(pt_path)} "
          f"(FP16, imgsz {imgsz}) — one-time, ~1-2 min ...")
    YOLO(pt_path, task=task).export(format="engine", half=True, imgsz=imgsz,
                                     device=0, dynamic=False, simplify=True,
                                     verbose=False)
    # Ultralytics names the engine after the source .pt (no imgsz suffix).
    # Rename to the imgsz-tagged path so the cache check above hits next run.
    default_engine = os.path.splitext(pt_path)[0] + ".engine"
    if os.path.isfile(default_engine) and default_engine != engine_path:
        os.replace(default_engine, engine_path)
    return engine_path if os.path.isfile(engine_path) else None


def _ensure_pose_pt():
    """Make sure yolov8s-pose.pt is in MODELS_DIR. Triggers Ultralytics'
    CDN download (drops the file in cwd) and moves it into place. Safe
    to call repeatedly."""
    if os.path.isfile(POSE_PT):
        return True
    os.makedirs(MODELS_DIR, exist_ok=True)
    print(f"[fight] {os.path.basename(POSE_PT)} missing — Ultralytics will "
          f"auto-download (~22 MB).")
    try:
        YOLO("yolov8s-pose.pt", task="pose")  # triggers CDN download
    except Exception as e:
        print(f"[fight] download failed: {e}")
        return False
    cwd_pt = os.path.join(os.getcwd(), "yolov8s-pose.pt")
    if os.path.isfile(cwd_pt):
        os.replace(cwd_pt, POSE_PT)
    return os.path.isfile(POSE_PT)


def find_fight_weights():
    """Return (weights_path, mode). Mode: 'custom' (a user-trained fight
    classifier YOLO at fight_model.pt) or 'pose' (yolov8s-pose engine +
    keypoint heuristics — the default)."""
    # 1) Custom trained fight model wins, but only if the user has actually
    #    placed one on disk. Don't try to auto-download — Ultralytics' CDN
    #    has no fight_model.pt; the call would just FileNotFoundError.
    if os.path.isfile(CUSTOM_FIGHT_ENGINE):
        return CUSTOM_FIGHT_ENGINE, "custom"
    if os.path.isfile(CUSTOM_FIGHT_MODEL):
        eng = _ensure_engine(CUSTOM_FIGHT_MODEL, CUSTOM_FIGHT_ENGINE,
                              imgsz=INFER_IMGSZ, task="detect")
        if eng:
            return eng, "custom"
        return CUSTOM_FIGHT_MODEL, "custom"

    # 2) Pose-based mode (default). Auto-download the .pt if missing,
    #    then export the TRT engine.
    _ensure_pose_pt()
    eng = _ensure_engine(POSE_PT, POSE_ENGINE,
                          imgsz=INFER_IMGSZ, task="pose")
    if eng:
        return eng, "pose"
    if os.path.isfile(POSE_PT):
        return POSE_PT, "pose"
    return "yolov8s-pose.pt", "pose"


def beep_async():
    if not HAVE_BEEP:
        return
    threading.Thread(target=winsound.Beep, args=(900, 350), daemon=True).start()


def _kp_visible(kps_row):
    """Keypoint is usable if its visibility/conf >= threshold."""
    return kps_row[2] >= KP_CONF_MIN


def _kp_dist(a, b):
    return float(np.hypot(a[0] - b[0], a[1] - b[1]))


def _track_mean_motion(kps, prev_kps):
    """Mean pixel velocity across visible keypoints. Used as a quick
    "is this person actually doing anything?" filter so static seated
    people don't accumulate fight evidence."""
    if prev_kps is None:
        return 0.0
    velocities = []
    for k in range(17):
        if not (_kp_visible(kps[k]) and _kp_visible(prev_kps[k])):
            continue
        velocities.append(_kp_dist(kps[k, :2], prev_kps[k, :2]))
    if not velocities:
        return 0.0
    return float(np.mean(velocities))


def _spine_angle_deg(kps):
    """Angle of the spine line from vertical, in degrees (0 = upright,
    90 = flat on the ground). Returns None if either shoulder/hip is
    not confidently visible."""
    if not (_kp_visible(kps[KP_L_SHOULDER]) and _kp_visible(kps[KP_R_SHOULDER])
            and _kp_visible(kps[KP_L_HIP]) and _kp_visible(kps[KP_R_HIP])):
        return None
    sh_mid = (kps[KP_L_SHOULDER, :2] + kps[KP_R_SHOULDER, :2]) * 0.5
    hip_mid = (kps[KP_L_HIP, :2] + kps[KP_R_HIP, :2]) * 0.5
    dx = sh_mid[0] - hip_mid[0]
    dy = hip_mid[1] - sh_mid[1]   # flip y so "up" is positive
    if dx == 0.0 and dy == 0.0:
        return None
    return float(np.degrees(np.arctan2(abs(dx), max(abs(dy), 1e-3))))


class PoseDetector:
    """Runs the YOLOv8-pose engine + ByteTrack and returns per-person
    bbox + 17 keypoints + stable track id."""

    def __init__(self, weights_path, mode):
        self.mode = mode
        is_engine = weights_path.lower().endswith(".engine")
        task = "detect" if mode == "custom" else "pose"
        self.model = YOLO(weights_path, task=task)
        self.is_engine = is_engine
        self.device = 0 if _has_cuda() else "cpu"
        self.use_half = (not is_engine) and _has_cuda()
        if mode == "custom":
            raw_names = getattr(getattr(self.model, "model", None), "names", None)
            if raw_names is None:
                raw_names = getattr(self.model, "names", {})
            if isinstance(raw_names, dict):
                self.label_for = dict(raw_names)
            else:
                self.label_for = {i: n for i, n in enumerate(raw_names)}

    def detect_persons(self, frame):
        """Returns list of dicts: {bbox, conf, track_id, keypoints (np.ndarray
        shape (17, 3): x, y, confidence)}.

        track_id is None until ByteTrack confirms the track."""
        kwargs = {
            "conf": PERSON_CONF,
            "imgsz": INFER_IMGSZ,
            "device": self.device,
            "verbose": False,
            "persist": True,
            "tracker": "bytetrack.yaml",
            "classes": [0],   # person only
        }
        if self.use_half:
            kwargs["half"] = True
        result = self.model.track(frame, **kwargs)[0]
        out = []
        if result.boxes is None:
            return out
        kp_arr = None
        if getattr(result, "keypoints", None) is not None:
            try:
                kp_data = result.keypoints.data  # tensor (N, 17, 3)
                kp_arr = kp_data.cpu().numpy()
            except Exception:
                kp_arr = None
        for i, box in enumerate(result.boxes):
            x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
            conf = float(box.conf[0])
            tid = None if box.id is None else int(box.id[0])
            kps = (kp_arr[i] if (kp_arr is not None and i < len(kp_arr))
                   else np.zeros((17, 3), dtype=np.float32))
            out.append({"bbox": (x1, y1, x2, y2), "conf": conf,
                        "track_id": tid, "keypoints": kps})
        return out

    def detect_custom(self, frame):
        """For the optional trained-fight-classification YOLO path. Returns
        a list of {bbox, label, conf} — every detection is treated as a
        fight indicator (same convention as the weapon detector's custom)."""
        kwargs = {"conf": CUSTOM_CONF, "imgsz": INFER_IMGSZ,
                  "device": self.device, "verbose": False}
        if self.use_half:
            kwargs["half"] = True
        result = self.model.predict(frame, **kwargs)[0]
        out = []
        if result.boxes is None:
            return out
        for box in result.boxes:
            cls = int(box.cls[0])
            conf = float(box.conf[0])
            x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
            out.append({"bbox": (x1, y1, x2, y2),
                        "label": self.label_for.get(cls, str(cls)),
                        "conf": conf})
        return out


def compute_fight_signals(persons, prev_kps_by_tid, spine_history=None,
                           prev_prev_kps_by_tid=None):
    """Given current persons, previous frame's keypoints, and per-track
    spine-angle history, return a list of signal dicts. Each signal
    contributes to one or two track scores.

    The signal-level gates that keep non-fight motion (walking past,
    hugging, sitting together) from triggering false fights:
      - idle-track gate: tracks whose mean keypoint velocity is below
        IDLE_MOTION_THRESHOLD emit no signals at all.
      - direction gate (strike/kick): a fast wrist/ankle only counts if
        its velocity vector points TOWARD the victim's body. A walking
        arm-swing is fast but parallel to the body, so it doesn't fire.
      - raised-arm gate (strike): the wrist must be at or above its
        same-side hip. A wrist below the hip moving fast is walking
        arm-swing, not striking.
      - grapple both-active: BOTH tracks in a grapple must be moving
        (not just one). Cuddling almost always has one stiller person.
      - grapple jerk gate: at least one overlapping keypoint must show
        a sudden change in velocity (high jerk). Cuddles are smooth;
        fights are chaotic.
      - fall transition: a horizontal spine only counts as a fall if the
        same track had an upright spine within the last FALL_HISTORY_S.

    A separate evidence-layer gate (FightEvidence.view_for) demands that
    strike/kick-driven flags accumulate at least SUSTAINED_STRIKE_HITS
    hits within SUSTAINED_WINDOW_S — one stray near-miss never flags.
    """
    signals = []
    if not persons:
        return signals
    spine_history = spine_history or {}

    persons_with_tid = [p for p in persons if p["track_id"] is not None]

    # ---- Per-track motion + active set. Idle tracks contribute nothing. ----
    motion_by_tid = {}
    active_tids = set()
    for p in persons_with_tid:
        tid = p["track_id"]
        prev_kps = prev_kps_by_tid.get(tid)
        m = _track_mean_motion(p["keypoints"], prev_kps)
        motion_by_tid[tid] = m
        if m >= IDLE_MOTION_THRESHOLD:
            active_tids.add(tid)

    active_persons = [p for p in persons_with_tid
                      if p["track_id"] in active_tids]

    # ---- Strike + kick: per active track, check wrist/ankle velocity AND
    #      proximity to another track's head/torso. (Velocity gate already
    #      excludes idle tracks naturally; we still skip to keep things
    #      consistent.) ----
    for p in active_persons:
        tid = p["track_id"]
        kps = p["keypoints"]
        prev_kps = prev_kps_by_tid.get(tid)
        if prev_kps is None:
            continue

        # Wrists -> strikes
        for kp_idx in WRIST_KPS:
            if not (_kp_visible(kps[kp_idx]) and _kp_visible(prev_kps[kp_idx])):
                continue
            wrist_pt = kps[kp_idx, :2]
            prev_wrist_pt = prev_kps[kp_idx, :2]
            vel_vec = wrist_pt - prev_wrist_pt
            vel = float(np.hypot(vel_vec[0], vel_vec[1]))
            if vel < WRIST_STRIKE_VEL:
                continue
            # Raised-arm gate: a wrist hanging by the hip moving fast is
            # walking arm-swing, not a strike. In image coords smaller y
            # is higher up, so "wrist above hip" means wrist.y < hip.y.
            if STRIKE_REQUIRE_RAISED_ARM:
                hip_idx = (KP_L_HIP if kp_idx == KP_L_WRIST else KP_R_HIP)
                if _kp_visible(kps[hip_idx]) and wrist_pt[1] > kps[hip_idx, 1]:
                    continue
            vel_unit = vel_vec / max(vel, 1e-6)
            # Find the nearest other-track head/torso point AND check that
            # the wrist is moving toward it. Victim does NOT have to be
            # active — being on the receiving end is fine.
            for q in persons_with_tid:
                if q is p:
                    continue
                target_pts = [q["keypoints"][k, :2]
                              for k in HEAD_TORSO_KPS
                              if _kp_visible(q["keypoints"][k])]
                if not target_pts:
                    continue
                target_pt = min(target_pts, key=lambda tp: _kp_dist(wrist_pt, tp))
                min_d = _kp_dist(wrist_pt, target_pt)
                if min_d >= STRIKE_RADIUS:
                    continue
                toward = target_pt - wrist_pt
                toward_norm = float(np.hypot(toward[0], toward[1]))
                if toward_norm < 1e-6:
                    continue
                toward_unit = toward / toward_norm
                dot = float(vel_unit[0] * toward_unit[0]
                            + vel_unit[1] * toward_unit[1])
                if dot < STRIKE_DIRECTION_DOT:
                    continue
                # Magnitude weighted by how aimed the motion is.
                mag = min(2.0, vel / WRIST_STRIKE_VEL) * (0.5 + 0.5 * dot)
                signals.append({
                    "type": "strike",
                    "attacker": tid,
                    "victim": q["track_id"],
                    "magnitude": mag,
                })

        # Ankles -> kicks
        for kp_idx in ANKLE_KPS:
            if not (_kp_visible(kps[kp_idx]) and _kp_visible(prev_kps[kp_idx])):
                continue
            ankle_pt = kps[kp_idx, :2]
            prev_ankle_pt = prev_kps[kp_idx, :2]
            vel_vec = ankle_pt - prev_ankle_pt
            vel = float(np.hypot(vel_vec[0], vel_vec[1]))
            if vel < ANKLE_KICK_VEL:
                continue
            vel_unit = vel_vec / max(vel, 1e-6)
            for q in persons_with_tid:
                if q is p:
                    continue
                target_pts = [q["keypoints"][k, :2]
                              for k in HEAD_TORSO_KPS + ANKLE_KPS
                              if _kp_visible(q["keypoints"][k])]
                if not target_pts:
                    continue
                target_pt = min(target_pts, key=lambda tp: _kp_dist(ankle_pt, tp))
                min_d = _kp_dist(ankle_pt, target_pt)
                if min_d >= KICK_RADIUS:
                    continue
                toward = target_pt - ankle_pt
                toward_norm = float(np.hypot(toward[0], toward[1]))
                if toward_norm < 1e-6:
                    continue
                toward_unit = toward / toward_norm
                dot = float(vel_unit[0] * toward_unit[0]
                            + vel_unit[1] * toward_unit[1])
                if dot < KICK_DIRECTION_DOT:
                    continue
                mag = min(2.0, vel / ANKLE_KICK_VEL) * (0.5 + 0.5 * dot)
                signals.append({
                    "type": "kick",
                    "attacker": tid,
                    "victim": q["track_id"],
                    "magnitude": mag,
                })

    # ---- Grapple: two tracks with several overlapping keypoints AND at
    #      least one of those keypoints is moving fast AND the motion is
    #      jerky (velocity changing frame-to-frame). Three gates against
    #      hugs/cuddles:
    #        - BOTH tracks must be active (cuddles usually have one stiller
    #          person; fights have both jerking).
    #        - At least one overlapping keypoint must be moving fast.
    #        - At least one overlapping keypoint must show high jerk (a
    #          sudden change in velocity) — cuddles are smooth, fights chaotic.
    # ----
    prev_prev_kps_by_tid = prev_prev_kps_by_tid or {}
    for i in range(len(persons_with_tid)):
        for j in range(i + 1, len(persons_with_tid)):
            p1, p2 = persons_with_tid[i], persons_with_tid[j]
            t1, t2 = p1["track_id"], p2["track_id"]
            # Both-active gate (was: either-active).
            if GRAPPLE_BOTH_ACTIVE:
                if t1 not in active_tids or t2 not in active_tids:
                    continue
            else:
                if t1 not in active_tids and t2 not in active_tids:
                    continue
            kp1, kp2 = p1["keypoints"], p2["keypoints"]
            prev1 = prev_kps_by_tid.get(t1)
            prev2 = prev_kps_by_tid.get(t2)
            prev_prev1 = prev_prev_kps_by_tid.get(t1)
            prev_prev2 = prev_prev_kps_by_tid.get(t2)
            # Bbox proximity gate so we don't run 17x17 distance for far pairs.
            (a1, b1, a2, b2) = p1["bbox"]
            (c1, d1, c2, d2) = p2["bbox"]
            x_close = max(a1, c1) - min(a2, c2) < GRAPPLE_RADIUS * 2
            y_close = max(b1, d1) - min(b2, d2) < GRAPPLE_RADIUS * 2
            if not (x_close and y_close):
                continue

            overlap = 0
            moving_overlap = 0
            jerky_overlap = 0
            for k in range(17):
                if not _kp_visible(kp1[k]):
                    continue
                pt = kp1[k, :2]
                # Current velocity (t-1 -> t) for this keypoint on track 1.
                v1 = (_kp_dist(pt, prev1[k, :2])
                      if (prev1 is not None and _kp_visible(prev1[k]))
                      else 0.0)
                # Previous velocity (t-2 -> t-1), used for jerk.
                v1_prev = (_kp_dist(prev1[k, :2], prev_prev1[k, :2])
                           if (prev1 is not None and prev_prev1 is not None
                               and _kp_visible(prev1[k])
                               and _kp_visible(prev_prev1[k]))
                           else 0.0)
                for k2 in range(17):
                    if not _kp_visible(kp2[k2]):
                        continue
                    if _kp_dist(pt, kp2[k2, :2]) >= GRAPPLE_RADIUS:
                        continue
                    overlap += 1
                    v2 = (_kp_dist(kp2[k2, :2], prev2[k2, :2])
                          if (prev2 is not None and _kp_visible(prev2[k2]))
                          else 0.0)
                    v2_prev = (_kp_dist(prev2[k2, :2], prev_prev2[k2, :2])
                               if (prev2 is not None and prev_prev2 is not None
                                   and _kp_visible(prev2[k2])
                                   and _kp_visible(prev_prev2[k2]))
                               else 0.0)
                    if max(v1, v2) >= GRAPPLE_MIN_KP_VEL:
                        moving_overlap += 1
                    # Jerk = absolute change in velocity magnitude.
                    if max(abs(v1 - v1_prev), abs(v2 - v2_prev)) >= GRAPPLE_MIN_JERK:
                        jerky_overlap += 1
                    break
            if (overlap >= GRAPPLE_KP_COUNT
                    and moving_overlap >= 1
                    and jerky_overlap >= 1):
                mag = min(2.0, overlap / float(GRAPPLE_KP_COUNT))
                signals.append({
                    "type": "grapple",
                    "tracks": (t1, t2),
                    "magnitude": mag,
                })

    # ---- Fall: spine angle just went from upright to horizontal. ----
    for p in persons_with_tid:
        tid = p["track_id"]
        if tid not in active_tids:
            # No motion at all -> can't be a fall in progress.
            continue
        ang = _spine_angle_deg(p["keypoints"])
        if ang is None or ang < FALL_SPINE_ANGLE:
            continue
        # Require the same track to have been upright recently. People who
        # were ALREADY seated (slouched at a desk, sitting on the floor)
        # have no upright frame in their history, so they don't fire.
        hist = spine_history.get(tid, [])
        if not any(h <= FALL_UPRIGHT_THRESHOLD for h in hist):
            continue
        mag = min(2.0, (ang - FALL_SPINE_ANGLE) / 30.0 + 0.5)
        signals.append({
            "type": "fall",
            "track": tid,
            "angle": ang,
            "magnitude": mag,
        })

    return signals


class FightEvidence:
    """Per-(camera, track_id) score, accumulating fight signals over time
    and decaying when nothing happens. Same TrackEvidence pattern as the
    weapon and item-search features."""

    GAIN_BY_TYPE = {
        "strike":  GAIN_STRIKE,
        "kick":    GAIN_STRIKE,
        "grapple": GAIN_GRAPPLE,
        "fall":    GAIN_FALL,
    }

    def __init__(self):
        # (cam_i, tid) -> dict with: score, last_hit_t, last_signal,
        # last_bbox, strike_hits (list of timestamps for sustained-pattern
        # gate), last_grapple_t, last_fall_t.
        self._tracks = {}

    @staticmethod
    def _new_entry():
        return {"score": 0.0, "strike_hits": [],
                "last_grapple_t": 0.0, "last_fall_t": 0.0,
                "last_bbox": None, "last_hit_t": 0.0,
                "last_signal": None}

    def update(self, cam_i, persons, signals):
        now = time.time()

        # Decay everything on this camera.
        for k in list(self._tracks.keys()):
            if k[0] != cam_i:
                continue
            self._tracks[k]["score"] *= EV_DECAY
            # Trim old strike timestamps so the sustained-pattern gate
            # doesn't see hits from minutes ago.
            self._tracks[k]["strike_hits"] = [
                t for t in self._tracks[k].get("strike_hits", [])
                if now - t <= SUSTAINED_WINDOW_S
            ]
            if self._tracks[k]["score"] < EV_DROP_SCORE:
                del self._tracks[k]

        # Refresh last-known bbox for every visible track (so we can keep
        # drawing a flagged box even if no signal lands this frame).
        for p in persons:
            tid = p.get("track_id")
            if tid is None:
                continue
            key = (cam_i, tid)
            if key in self._tracks:
                self._tracks[key]["last_bbox"] = p["bbox"]

        # Bump scores for each signal.
        for s in signals:
            gain = self.GAIN_BY_TYPE.get(s["type"], 0.0) * s.get("magnitude", 1.0)
            tids = []
            if s["type"] in ("strike", "kick"):
                tids = [s["attacker"], s["victim"]]
            elif s["type"] == "grapple":
                tids = list(s["tracks"])
            elif s["type"] == "fall":
                tids = [s["track"]]
            for tid in tids:
                if tid is None:
                    continue
                key = (cam_i, tid)
                cur = self._tracks.get(key) or self._new_entry()
                cur_bbox = cur.get("last_bbox")
                for p in persons:
                    if p.get("track_id") == tid:
                        cur_bbox = p["bbox"]
                        break
                cur["score"] = min(EV_MAX_SCORE, cur.get("score", 0.0) + gain)
                cur["last_hit_t"] = now
                cur["last_signal"] = s["type"]
                cur["last_bbox"] = cur_bbox
                if s["type"] in ("strike", "kick"):
                    cur.setdefault("strike_hits", []).append(now)
                elif s["type"] == "grapple":
                    cur["last_grapple_t"] = now
                elif s["type"] == "fall":
                    cur["last_fall_t"] = now
                self._tracks[key] = cur

    def view_for(self, cam_i):
        now = time.time()
        out = []
        for (ci, tid), v in self._tracks.items():
            if ci != cam_i:
                continue
            in_grace = (now - v.get("last_hit_t", 0.0)) < FLAG_HOLD_S
            # Sustained-pattern gate: a score crossing EV_FLAG_SCORE only
            # flags if the evidence came from EITHER (a) >= N strike/kick
            # hits within SUSTAINED_WINDOW_S, OR (b) a recent grapple/fall
            # signal (those have their own strict gates already).
            recent_strike_hits = sum(
                1 for t in v.get("strike_hits", [])
                if now - t <= SUSTAINED_WINDOW_S)
            recent_grapple = (now - v.get("last_grapple_t", 0.0)
                              ) <= SUSTAINED_WINDOW_S
            recent_fall = (now - v.get("last_fall_t", 0.0)
                           ) <= SUSTAINED_WINDOW_S
            sustained_ok = (recent_strike_hits >= SUSTAINED_STRIKE_HITS
                            or recent_grapple or recent_fall)
            score_ok = (v["score"] >= EV_FLAG_SCORE) or (
                in_grace and v["score"] > EV_DROP_SCORE * 2)
            flagged = sustained_ok and score_ok
            out.append({
                "track_id": tid, "bbox": v.get("last_bbox"),
                "score": v["score"], "signal": v.get("last_signal"),
                "flagged": flagged,
            })
        return out


class CameraStream:
    def __init__(self, src, label):
        self.src = src
        self.label = label
        self.grabber = FrameGrabber(src) if src is not None else None

    def read(self):
        if self.grabber is None:
            placeholder = np.zeros((CAM_H, CAM_W, 3), dtype=np.uint8)
            cv2.putText(placeholder, f"{self.label}: Disabled",
                        (140, CAM_H // 2), cv2.FONT_HERSHEY_SIMPLEX,
                        1, (160, 160, 160), 2)
            return placeholder, False
        ok, frame = self.grabber.read()
        if not ok:
            placeholder = np.zeros((CAM_H, CAM_W, 3), dtype=np.uint8)
            cv2.putText(placeholder, f"{self.label}: No Signal",
                        (120, CAM_H // 2), cv2.FONT_HERSHEY_SIMPLEX,
                        1, (0, 0, 255), 2)
            return placeholder, False
        return cv2.resize(frame, (CAM_W, CAM_H)), True

    def release(self):
        if self.grabber is not None:
            self.grabber.release()


def _draw_skeleton(frame, kps, color):
    for a, b in POSE_SKELETON:
        if not (_kp_visible(kps[a]) and _kp_visible(kps[b])):
            continue
        pa = (int(kps[a, 0]), int(kps[a, 1]))
        pb = (int(kps[b, 0]), int(kps[b, 1]))
        cv2.line(frame, pa, pb, color, 1, cv2.LINE_AA)
    for k in range(17):
        if not _kp_visible(kps[k]):
            continue
        cv2.circle(frame, (int(kps[k, 0]), int(kps[k, 1])), 2, color, -1)


class FightMonitor:
    WIN = "Dual-Cam Fight Detector  [S=snapshot  Q=quit]"

    def __init__(self, sources, weights_path, mode):
        self.detector = PoseDetector(weights_path, mode)
        self.mode = mode
        self.streams = [
            CameraStream(sources[0], "Camera 1"),
            CameraStream(sources[1], "Camera 2"),
        ]
        os.makedirs(EVIDENCE_DIR, exist_ok=True)
        self.evidence = [FightEvidence(), FightEvidence()]
        # Per-camera previous-frame keypoints, keyed by track_id.
        self._prev_kps = [{}, {}]
        # One frame older still — needed to compute jerk (change in
        # velocity) for the grapple signal's chaotic-motion gate.
        self._prev_prev_kps = [{}, {}]
        # Per-camera per-track recent spine angles, used by the fall
        # signal's transition test (was-upright-then-horizontal).
        self._spine_history = [{}, {}]
        # ~1.5 seconds of history at typical 30 FPS inference. Long enough
        # to distinguish "was standing, just fell" from "has been sitting".
        self._spine_hist_max = 45
        self.last_alert_t = 0.0
        self.last_beep_t = 0.0
        self.last_autosave_t = 0.0

    # ---- pose mode ----------------------------------------------------

    def _process_pose(self, frame, cam_i):
        persons = self.detector.detect_persons(frame)
        # Update per-track spine-angle history (used by fall signal).
        history = self._spine_history[cam_i]
        seen_tids = set()
        for p in persons:
            tid = p.get("track_id")
            if tid is None:
                continue
            seen_tids.add(tid)
            ang = _spine_angle_deg(p["keypoints"])
            if ang is None:
                continue
            buf = history.setdefault(tid, [])
            buf.append(ang)
            if len(buf) > self._spine_hist_max:
                del buf[: len(buf) - self._spine_hist_max]
        # Drop history for tracks ByteTrack no longer reports — keeps
        # the dict from leaking memory over long runs.
        for stale in [t for t in history if t not in seen_tids]:
            del history[stale]

        signals = compute_fight_signals(
            persons, self._prev_kps[cam_i],
            spine_history=history,
            prev_prev_kps_by_tid=self._prev_prev_kps[cam_i],
        )
        self.evidence[cam_i].update(cam_i, persons, signals)
        # Slide the keypoint history forward: t-1 becomes t-2, current becomes t-1.
        self._prev_prev_kps[cam_i] = self._prev_kps[cam_i]
        self._prev_kps[cam_i] = {p["track_id"]: p["keypoints"]
                                  for p in persons
                                  if p["track_id"] is not None}
        view = self.evidence[cam_i].view_for(cam_i)
        return persons, signals, view

    def _draw_pose(self, frame, persons, view):
        flagged_tids = {v["track_id"] for v in view if v["flagged"]}
        # Skeletons for everyone (faint for non-flagged, solid for flagged).
        for p in persons:
            tid = p.get("track_id")
            color = (0, 0, 255) if tid in flagged_tids else (140, 140, 140)
            _draw_skeleton(frame, p["keypoints"], color)
            x1, y1, x2, y2 = p["bbox"]
            if tid in flagged_tids:
                # Strong red box on the flagged person; persists across
                # detection misses via FightEvidence's last_bbox.
                continue
            cv2.rectangle(frame, (x1, y1), (x2, y2), (160, 160, 160), 1)

        # Flagged tracks: red box + label, even if track is currently invisible.
        for v in view:
            if not v["flagged"] or v["bbox"] is None:
                continue
            x1, y1, x2, y2 = v["bbox"]
            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 0, 255), 3)
            label = f"FIGHT  T#{v['track_id']}  {v['signal'] or '?'}  s={v['score']:.2f}"
            (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 2)
            ty = max(y1 - 6, th + 4)
            cv2.rectangle(frame, (x1, ty - th - 6), (x1 + tw + 8, ty + 4),
                          (0, 0, 255), -1)
            cv2.putText(frame, label, (x1 + 4, ty),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2)

    # ---- custom mode (trained fight YOLO) -----------------------------

    def _process_custom(self, frame):
        return self.detector.detect_custom(frame)

    def _draw_custom(self, frame, dets):
        for d in dets:
            x1, y1, x2, y2 = d["bbox"]
            text = f"{d['label']}  {d['conf']:.0%}"
            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 0, 255), 3)
            (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
            ty = max(y1 - 6, th + 4)
            cv2.rectangle(frame, (x1, ty - th - 6), (x1 + tw + 8, ty + 4),
                          (0, 0, 255), -1)
            cv2.putText(frame, text, (x1 + 4, ty),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

    # ---- shared helpers -----------------------------------------------

    def _camera_label(self, frame, label, n_flagged, n_persons, n_signals):
        cv2.rectangle(frame, (0, 0), (CAM_W, 22), (0, 0, 0), -1)
        bar = (f"{label}   flagged={n_flagged}/{n_persons} "
               f"signals={n_signals}")
        cv2.putText(frame, bar, (8, 16),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

    def _summary(self, per_cam):
        parts = []
        for i, info in enumerate(per_cam):
            if not info.get("alert"):
                continue
            if self.mode == "custom":
                top = info.get("top")
                if top is not None:
                    parts.append(f"cam{i + 1}: {top['label']} {top['conf']:.0%}")
            else:
                signals = info.get("signals") or []
                if signals:
                    types = {}
                    for s in signals:
                        types[s["type"]] = types.get(s["type"], 0) + 1
                    desc = ", ".join(f"{k}x{v}" for k, v in types.items())
                    parts.append(f"cam{i + 1}: {desc}")
                else:
                    parts.append(f"cam{i + 1}: flagged track")
        return " | ".join(parts)

    def _save_snapshot(self, output, prefix):
        ts = time.strftime("%Y%m%d_%H%M%S")
        fn = os.path.join(EVIDENCE_DIR, f"{prefix}_{ts}.jpg")
        cv2.imwrite(fn, output)
        print(f"[snapshot] saved {fn}")

    # ---- main loop ----------------------------------------------------

    def start(self):
        cv2.namedWindow(self.WIN, cv2.WINDOW_AUTOSIZE)
        print(f"Fight detector running (mode={self.mode}). S=snapshot, Q=quit.")
        last_summary = ""

        while True:
            frames = []
            per_cam_info = []

            for idx, s in enumerate(self.streams):
                frame, ok = s.read()
                if not ok or s.grabber is None:
                    frames.append(frame)
                    per_cam_info.append({"alert": False})
                    continue

                if self.mode == "custom":
                    dets = self._process_custom(frame)
                    self._draw_custom(frame, dets)
                    top = max(dets, key=lambda d: d["conf"], default=None)
                    info = {"alert": bool(dets), "top": top}
                    self._camera_label(frame, s.label,
                                        n_flagged=len(dets),
                                        n_persons=0, n_signals=0)
                else:
                    persons, signals, view = self._process_pose(frame, idx)
                    self._draw_pose(frame, persons, view)
                    n_flagged = sum(1 for v in view if v["flagged"])
                    info = {"alert": n_flagged > 0,
                             "signals": signals,
                             "n_flagged": n_flagged}
                    self._camera_label(frame, s.label,
                                        n_flagged=n_flagged,
                                        n_persons=len(persons),
                                        n_signals=len(signals))
                frames.append(frame)
                per_cam_info.append(info)

            now = time.time()
            any_alert = any(i.get("alert") for i in per_cam_info)
            if any_alert:
                self.last_alert_t = now
                summary = self._summary(per_cam_info)
                if summary:
                    last_summary = summary
                if now - self.last_beep_t >= BEEP_COOLDOWN_S:
                    self.last_beep_t = now
                    beep_async()

            combined = np.hstack(frames)
            in_alert = (now - self.last_alert_t) < ALERT_HOLD_S
            banner = np.zeros((STATUS_BAR_H, CAM_W * 2, 3), dtype=np.uint8)
            if in_alert:
                bright = int((now * 4) % 2) == 0
                banner[:] = (0, 0, 255) if bright else (0, 0, 140)
                msg = f"!! POSSIBLE FIGHT !!   {last_summary}"
                txt_color = (255, 255, 255)
            else:
                banner[:] = (40, 40, 40)
                msg = "Monitoring...  no fight detected"
                txt_color = (200, 200, 200)
            cv2.putText(banner, msg, (10, 22),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.65, txt_color, 2)

            output = np.vstack([combined, banner])
            cv2.imshow(self.WIN, output)

            if any_alert and now - self.last_autosave_t >= AUTO_SAVE_COOLDOWN_S:
                self.last_autosave_t = now
                self._save_snapshot(output, prefix="fight")

            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord("s"):
                self._save_snapshot(output, prefix="manual")

        for s in self.streams:
            s.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    # Optional: launcher-supplied video file overrides camera streams entirely.
    # Used when the user picks "Video file" in the Fight Detection source
    # toggle in app.py. Source 1 is the video; source 2 is disabled.
    fight_video = os.environ.get("BRITISH_FIGHT_VIDEO")
    if fight_video:
        if not os.path.isfile(fight_video):
            print(f"BRITISH_FIGHT_VIDEO points at a non-existent file: {fight_video}")
            sys.exit(1)
        sources = [fight_video, None]
        print(f"Video mode: {fight_video}")
    elif os.environ.get("BRITISH_NO_CONFIG") == "1":
        from dual_camera_viewer import load_sources_from_last_config
        sources = load_sources_from_last_config()
        if not sources:
            print("No saved camera config — open the launcher and configure cameras first.")
            sys.exit(1)
    else:
        gui = CameraConfigGUI()
        gui.root.title("Fight Detector - Camera Setup")
        sources = gui.run()
        if not sources:
            print("Cancelled.")
            sys.exit(0)

    print(f"Camera 1: {sources[0]}")
    print(f"Camera 2: {sources[1]}")

    weights, mode = find_fight_weights()
    runtime = "TensorRT FP16 GPU" if weights.lower().endswith(".engine") \
        else ("PyTorch FP16 GPU" if _has_cuda() else "PyTorch CPU")
    print(f"Loading model: {weights}")
    print(f"  mode={mode}  runtime={runtime}  imgsz={INFER_IMGSZ}")
    if mode == "pose":
        print("Pose mode -> YOLOv8s-pose + ByteTrack + keypoint heuristics "
              "(strike / kick / grapple / fall).")
        print("To use a trained fight-classification YOLO model instead, "
              f"save it as: {CUSTOM_FIGHT_MODEL}")
    else:
        print("Custom fight model: every detected class is treated as a fight indicator.")

    monitor = FightMonitor(sources, weights, mode)
    monitor.start()
