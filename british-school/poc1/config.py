# ─── config.py — constants only, no functions, no imports ─────────────────────
# Switch RTSP_URL to the active source. @ in password URL-encoded as %40.

# Webcam (laptop/USB) — 0 = default camera, 1 = second camera:
#RTSP_URL = 0

# Testing — direct IP camera at <private-ip>:
RTSP_URL = "rtsp://REDACTED:REDACTED@<private-ip>:554/stream1"

# Testing — direct IP camera at 11.6.23.13 (Hikvision, no DVR):
#RTSP_URL = "rtsp://REDACTED:REDACTED@11.6.23.13:554/Streaming/Channels/101"

# Production — DVR <private-ip> Camera 09, channel 902 (IT_room):
#RTSP_URL = "rtsp://REDACTED:REDACTED@<private-ip>:554/Streaming/Channels/902"

# FFmpeg options for H.265 low-latency RTSP capture.
# Set via os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] before VideoCapture().
FFMPEG_OPTIONS = (
    "rtsp_transport;tcp"
    "|fflags;nobuffer"
    "|flags;low_delay"
    "|max_delay;0"
    "|reorder_queue_size;0"
    "|stimeout;5000000"         # socket timeout 5 s — triggers reconnect on network drop
)

# Model paths — relative to poc/ (run app.py from poc/ directory)
PT_MODEL     = "yolov8s.pt"
ENGINE_MODEL = "yolov8s.engine"   # auto-generated on first run; cached for subsequent runs

# Inference settings
CONFIDENCE       = 0.40           # minimum detection confidence (person class)
INFER_IMGSZ      = 320            # inference resolution; increase to 640 for higher accuracy
INFERENCE_DEVICE = 0              # int required for TRT export — do NOT use "cuda" string

# Frame geometry — reader resizes to this before passing to inference
FRAME_W = 320
FRAME_H = 240

# Counting line position — vertical line (fraction of frame width from left)
# Use LINE_X_NORM for side-mounted cameras where people walk left-to-right
LINE_X_NORM = 0.5

# ByteTrack buffer — 3 s at 15 fps; prevents premature track loss during slow movement
TRACK_BUFFER = 45
