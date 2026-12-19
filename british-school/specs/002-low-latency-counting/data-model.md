# Data Model: Low-Latency Single-Camera People Counting

**Branch**: `002-low-latency-counting` | **Date**: 2026-03-11

---

## Entities

### FrameSlot
Shared memory cell between the reader thread and the inference thread.

| Field | Type | Description |
|---|---|---|
| frame | `np.ndarray \| None` | Latest raw BGR frame from DVR, resized to inference size. `None` if not yet connected. |
| lock | `threading.Lock` | Protects frame reference swap. |

**Invariant**: Only the reader thread writes. Only the inference thread reads. Reference swap is atomic under the lock.

---

### RawFrame
A single decoded video frame from the DVR stream.

| Field | Type | Description |
|---|---|---|
| pixels | `np.ndarray` | BGR image, shape `(H, W, 3)`, dtype `uint8`. H=240, W=320 after resize. |
| origin | RTSP channel | Always channel 702 (Camera 07 sub-stream) in this POC. |

---

### Detection
One person detected by the AI model in a single frame.

| Field | Type | Description |
|---|---|---|
| bbox | `(x1, y1, x2, y2)` | Pixel coordinates of bounding box. |
| confidence | `float` | Model confidence score, 0.0–1.0. |
| class_id | `int` | Always 0 (person). |

**Constraint**: Only detections with `confidence ≥ CONFIDENCE_THRESHOLD` (0.40) are retained.

---

### Track
A persistent identity assigned to a detected person across frames by ByteTrack.

| Field | Type | Description |
|---|---|---|
| tracker_id | `int` | Unique ID assigned by ByteTrack. Monotonically increasing within a session. |
| bbox | `(x1, y1, x2, y2)` | Current bounding box (may be Kalman-predicted if detection missed). |
| history | internal | ByteTrack internal Kalman state — not exposed to application layer. |

**Lifecycle**: Created when a new detection appears. Persists across frames. Expires after ByteTrack's lost-track timeout (default 30 frames). Reset when operator presses `R`.

---

### CountingLine
A fixed horizontal line across the frame used to count crossings.

| Field | Type | Description |
|---|---|---|
| start | `sv.Point(0, H//2)` | Left endpoint at vertical midpoint. |
| end | `sv.Point(W, H//2)` | Right endpoint at vertical midpoint. |
| direction_in | bottom → top | Crossing from below the line upward increments IN. |
| direction_out | top → bottom | Crossing from above the line downward increments OUT. |

**Constraint**: Fixed at `y = frame_height // 2`. Not configurable via UI in this POC.

---

### SessionCount
Cumulative crossing counts for the current application session.

| Field | Type | Description |
|---|---|---|
| count_in | `int` | Total crossings in the IN direction since session start or last reset. |
| count_out | `int` | Total crossings in the OUT direction since session start or last reset. |

**Lifecycle**: Initialised to 0 at application start. Reset to 0 when operator presses `R` (also triggers ByteTrack reinitialisation). Discarded on application exit — not persisted.

---

### AnnotatedFrame
A display-ready frame with all overlays drawn, stored in the display slot.

| Field | Type | Description |
|---|---|---|
| pixels | `np.ndarray` | Copy of RawFrame with bounding boxes, labels, HUD overlay drawn. |
| count_in | `int` | Snapshot of SessionCount.count_in at time of annotation. |
| count_out | `int` | Snapshot of SessionCount.count_out at time of annotation. |

---

### InferenceRuntime
Tracks which inference path is active.

| Field | Type | Description |
|---|---|---|
| mode | `"tensorrt" \| "cuda"` | Active runtime. Set at startup, immutable during session. |
| model_path | `str` | Path to `.engine` (TRT) or `.pt` (CUDA fallback) file. |
| warn_shown | `bool` | Whether the CUDA fallback warning was printed. |

---

## State Transitions

### Application Startup
```
INIT
  → TRT available?
      YES → .engine exists? → YES: load engine → RUNNING(tensorrt)
                            → NO:  export engine → success? → RUNNING(tensorrt)
                                                            → fail: warn → RUNNING(cuda)
      NO  → warn → RUNNING(cuda)
```

### Reader Thread
```
DISCONNECTED → cap.open() → success? → CONNECTED → grab() loop → frame slot updated
                                      → fail: sleep 5s → DISCONNECTED
CONNECTED → grab() fail N times → DISCONNECTED (reconnect)
```

### Session Count Reset (R key)
```
RUNNING → R pressed → count_in=0, count_out=0, ByteTrack=new() → RUNNING
```

---

## Relationships

```
FrameSlot ──(written by)──► FrameReader thread
FrameSlot ──(read by)──────► InferenceEngine thread
InferenceEngine ──produces──► Detection[]
Detection[] ──fed into──────► ByteTrack → Track[]
Track[] ──fed into──────────► LineZone → SessionCount updates
SessionCount ──drawn onto───► AnnotatedFrame
AnnotatedFrame ──(read by)──► Main thread (cv2.imshow)
```
