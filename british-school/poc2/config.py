# ─── config.py — POC2: Cross-Camera Person Tracking ──────────────────────────

CAMERAS = {
    "CAM1-local": 0,
    #"CAM2-dvr":   "rtsp://REDACTED:REDACTED@<private-ip>:554/Streaming/Channels/902",
    # Testing — direct IP camera at <private-ip>:
    "CAM2-dvr" : "rtsp://REDACTED:REDACTED@<private-ip>:554/stream1",

    # Testing — direct IP camera at 11.6.23.13 (Hikvision, no DVR):
    #"CAM2-dvr" : "rtsp://REDACTED:REDACTED@11.6.23.13:554/Streaming/Channels/101"

    # Production — DVR <private-ip> Camera 09, channel 902 (IT_room):
    #"CAM2-dvr" : "rtsp://REDACTED:REDACTED@<private-ip>:554/Streaming/Channels/902"
}

# FFmpeg options for RTSP
FFMPEG_OPTIONS = (
    "rtsp_transport;tcp"
    "|fflags;nobuffer"
    "|flags;low_delay"
    "|max_delay;0"
    "|reorder_queue_size;0"
    "|stimeout;5000000"
)

# YOLO
PT_MODEL         = "yolov8s.pt"
CONFIDENCE       = 0.50
INFER_IMGSZ      = 320
INFERENCE_DEVICE = 0

# Frame geometry per camera
FRAME_W = 416
FRAME_H = 320

# ByteTrack — larger buffer = fewer track-ID resets on brief occlusions
TRACK_BUFFER = 90

# ── Multi-cue fusion ──────────────────────────────────────────────────────────
# Fused score = OSNET_WEIGHT * body_similarity + COLOR_WEIGHT * color_similarity
# Body embedding (OSNet AIN): captures overall appearance, shape, texture
# Color histogram (HSV torso+legs): explicit clothing color — orthogonal signal
OSNET_WEIGHT = 0.60
COLOR_WEIGHT = 0.40

# ── Margin-based matching ─────────────────────────────────────────────────────
# Prevents false positives from people who "happen to look similar".
# For cross-camera reacquisition: fused_score(target) - fused_score(second_best)
# must exceed MATCH_MARGIN to confirm the match.
# If two candidates score similarly → ambiguous → don't assign.
MATCH_MARGIN = 0.06

# ── Thresholds ────────────────────────────────────────────────────────────────
BODY_THRESHOLD = 0.46         # general identity fused match (lowered for 320p crops)
BODY_MARGIN    = 0.04         # margin required for general body match (best - second)

# Within-camera track reset: ByteTrack briefly loses then re-finds same person.
# Very low threshold OK — person is almost certainly still there, different tid only.
SAME_CAM_RESET_THRESHOLD = 0.38
SAME_CAM_RESET_WINDOW    = 3.0   # seconds — if target lost on same cam < this ago

# Cross-camera reacquisition: person moved from one camera to another.
# Lowered from 0.64 — at 320p resolution, OSNet cosine scores are much lower
# than benchmark values. Same-camera exclusion is the primary false positive guard.
CROSS_CAM_THRESHOLD = 0.48
CROSS_CAM_WINDOW    = 45.0    # seconds — beyond this, treat as cold search

# When target was seen on ANOTHER camera < LIVE_CAM_WINDOW seconds ago,
# raise the cross-cam threshold to CROSS_CAM_BLOCK_THRESHOLD to block
# strangers who score similarly while the real target is still elsewhere.
# 0.3s expires quickly so legitimate transitions (person walks between
# cameras in ~0.5-2s) are not blocked.
LIVE_CAM_WINDOW          = 0.3    # seconds — "target is actively on another camera"
CROSS_CAM_BLOCK_THRESHOLD = 0.68  # threshold used during LIVE_CAM_WINDOW

# Image-based target discovery (--target ref.jpg mode, _target_gid unknown yet)
TARGET_DISCOVER_THRESHOLD = 0.46
TARGET_DISCOVER_MARGIN    = 0.06

FACE_THRESHOLD = 0.55         # ArcFace cosine — secondary confirmation

# ── Hysteresis vote system (image-search / discovery mode only) ───────────────
# Votes increment above TARGET_DISCOVER_THRESHOLD, hold between HOLD and DISCOVER,
# decrement below HOLD. Prevents vote oscillation when score hovers near boundary.
TARGET_HOLD_THRESHOLD  = 0.42
TARGET_CONFIRM_FRAMES  = 4     # sustained frames needed to confirm from image

# ── Gallery settings ──────────────────────────────────────────────────────────
GALLERY_MAX_SIZE  = 20         # body embeddings per identity
GALLERY_DIVERSITY = 0.82       # reject new emb if similarity > this to any existing
TOPK_MATCH        = 3          # top-K gallery entries averaged for similarity score
COLOR_HIST_MAX    = 10         # color histograms kept per identity (rolling average)

# ── Display ───────────────────────────────────────────────────────────────────
SCORE_EMA   = 0.30             # smoothing for displayed target score %
GLOBAL_TIMEOUT = 60            # seconds — forget identity if unseen this long
