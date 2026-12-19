# Research: Low-Latency Single-Camera People Counting

**Branch**: `002-low-latency-counting` | **Date**: 2026-03-11

---

## 1. TensorRT Export & Runtime (YOLOv8 + Windows + CUDA 12.7)

### Decision
Use ultralytics' built-in TensorRT export path. Cache the `.engine` file alongside the `.pt` model. Fall back to standard CUDA inference if TRT is unavailable or export fails.

### How export works
```python
from ultralytics import YOLO
model = YOLO("yolov8n.pt")
model.export(format="engine", half=True, imgsz=320, device=0)
# Produces: yolov8n.engine (same directory as .pt)
```

Loading the cached engine on subsequent runs:
```python
model = YOLO("yolov8n.engine")   # ultralytics auto-detects .engine format
results = model.predict(frame, imgsz=320, half=True, verbose=False)
```

### TensorRT availability detection
```python
def trt_available() -> bool:
    # import alone is insufficient on Windows — DLLs can load but be wrong version.
    # Instantiating trt.Builder is the minimal real validation.
    try:
        import tensorrt as trt
        _ = trt.Builder(trt.Logger(trt.Logger.WARNING))
        return True
    except Exception:
        return False
```

On Windows the TRT DLLs must be on PATH. `import tensorrt` can succeed even when DLLs are version-mismatched. Instantiating `trt.Builder` catches real failures that a bare import misses.

### FP16 on RTX 2080 Ti
RTX 2080 Ti has TensorCores — FP16 is fully supported and recommended. `half=True` in both export and predict.

### Expected latency (batch=1, imgsz=320, RTX 2080 Ti)
| Runtime | Approx latency | FPS headroom @ 15fps budget |
|---|---|---|
| PyTorch CUDA FP32 | 6–9 ms | ~57 ms spare |
| PyTorch CUDA FP16 | 4–6 ms | ~60 ms spare |
| TensorRT FP16 | 2–3.5 ms | ~63 ms spare |

Speedup at batch=1: **1.5–2.5× over PyTorch CUDA FP16**. Smaller than batch=8+ because kernel launch overhead dominates at batch=1. All three runtimes are within the 66ms frame budget; TRT is preferred for future multi-camera scale-up where batch throughput matters.

### Known Windows issues
- **TRT version mismatch**: ultralytics ≥8.1 targets TensorRT 10.x. TRT 8.x engines are not compatible with TRT 10 loader. Install via `pip install tensorrt==10.x.x`. Check: `python -c "import tensorrt; print(tensorrt.__version__)"`.
- **cuDNN DLL conflict**: PyTorch and a standalone TRT install may each bring a different `cudnn64_*.dll`. Symptom: `OSError: [WinError 126]`. Fix: ensure cuDNN version in the CUDA toolkit bin dir matches `torch.backends.cudnn.version()`.
- **ONNX opset on TRT 8**: YOLOv8 exports at opset 17; TRT 8 only supports opset ≤16. If on TRT 8, add `opset=16` to export call. TRT 10 supports opset 17+.
- **`device` must be integer**: `device="cuda"` can fail during TRT export on some ultralytics versions. Always use `device=0`.
- **Path spaces**: ultralytics TRT export can fail with `FileNotFoundError` on Windows paths with spaces. Export from a space-free path if this occurs.
- **Engine not portable**: `.engine` encodes the exact GPU architecture (sm_75 for 2080 Ti). Cannot be used on a different GPU family.
- **Intermediate `.onnx` file**: export produces both `yolov8n.onnx` and `yolov8n.engine` in the same directory. The `.onnx` is not needed at runtime.
- **First export time**: 2–8 min for yolov8n, 8–20 min for yolov8m at imgsz=320 on RTX 2080 Ti. Subsequent loads: <1 second.

### Fallback strategy
```python
ENGINE_PATH = "yolov8n.engine"
PT_PATH     = "yolov8n.pt"

if trt_available() and not os.path.exists(ENGINE_PATH):
    try:
        YOLO(PT_PATH).export(format="engine", half=True, imgsz=320, device=0)
    except Exception as e:
        print(f"[WARN] TRT export failed: {e} — using CUDA fallback")
        ENGINE_PATH = PT_PATH   # fall back to .pt

model_path = ENGINE_PATH if os.path.exists(ENGINE_PATH) else PT_PATH
model = YOLO(model_path)
```

---

## 2. Decoupled RTSP Reader Threading

### Decision
Two threads + one main thread:
- **Reader thread**: tight `cap.grab()` loop, `cap.retrieve()` only on the inference cycle tick — stores latest raw frame in a shared slot.
- **Inference thread**: reads slot, runs YOLO, runs ByteTrack, updates annotated frame slot.
- **Main thread**: `cv2.imshow` + `cv2.waitKey(1)` — required on Windows (Win32 message pump).

### Why grab() not read()
`cap.read()` = `cap.grab()` + `cap.retrieve()` (always decodes). `cap.grab()` only advances the DVR buffer pointer without decoding. Calling `grab()` in a tight loop ensures we always have the freshest frame when `retrieve()` is called, eliminating buffer-induced latency.

```python
# Reader thread inner loop
while running:
    cap.grab()                    # fast — no decode, drains DVR buffer
    if should_retrieve():         # every Nth grab (inference rate)
        ret, frame = cap.retrieve()
        if ret:
            with lock:
                latest_frame = frame
```

### Shared frame slot
Use a simple Lock + reference swap (not a Queue). A `queue.Queue(maxsize=1)` with `put_nowait` + `get_nowait` is also valid but adds ~1µs overhead. The lock + reference swap is simpler and sufficient.

### FFmpeg options for H.265 low latency
```python
os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = (
    "rtsp_transport;tcp"
    "|fflags;nobuffer"
    "|flags;low_delay"
    "|max_delay;0"
    "|reorder_queue_size;0"
    "|stimeout;5000000"    # socket timeout 5s — prevents indefinite hang on network drop
)
```

| Flag | Effect | Priority |
|---|---|---|
| `rtsp_transport=tcp` | Forces TCP — eliminates UDP reorder/loss jitter buffer | Essential |
| `fflags=nobuffer` | Disables FFmpeg internal demux queue — most impactful latency flag | High |
| `flags=low_delay` | Disables B-frame decoder buffer (H.265 B-frames require future frames) | High |
| `max_delay=0` | Sets mux/demux delay to zero microseconds | High |
| `reorder_queue_size=0` | Disables packet reordering queue | Medium |
| `stimeout=5000000` | Socket timeout 5s — triggers reconnect instead of indefinite hang | Essential for robustness |

**Optional NVDEC hardware decode** (offloads H.265 decode from CPU entirely on RTX 2080 Ti):
```python
"|hwaccel;cuda"
# Note: omit hwaccel_output_format — lets FFmpeg copy back to CPU as NumPy array automatically
```

`CAP_PROP_BUFFERSIZE=1` on Windows pip-wheel OpenCV builds may be silently ignored — verify with `cap.get(cv2.CAP_PROP_BUFFERSIZE)`. The `fflags;nobuffer` FFmpeg flag is more reliable.

### cv2.imshow threading constraint
`cv2.imshow()` and `cv2.waitKey()` must be called from the **main thread** on Windows — they use the Win32 GUI event loop. Calling from a background thread causes silent failure or crash. Architecture must put all display calls in `main()`.

---

## 3. ByteTrack + LineZone (supervision 0.21+)

### Decision
Use `supervision.ByteTrack` for tracking and `supervision.LineZone` for line-crossing counting. ByteTrack is called every inference cycle only (not on every display frame).

### Correct API pattern
```python
import supervision as sv

# track_buffer=45 at 15fps (default 30 causes premature track loss at ~2s occlusion)
tracker   = sv.ByteTrack(track_buffer=45)
line_zone = sv.LineZone(start=sv.Point(0, h//2), end=sv.Point(w, h//2))
# Direction: crossing from start-side → end-side = "in". Swap points if counts are reversed.

# Called every frame (with or without YOLO running):
detections = sv.Detections.from_ultralytics(results)   # if YOLO ran this frame
# OR:
detections = sv.Detections.empty()                     # if YOLO was skipped this frame

detections = tracker.update_with_detections(detections)   # ALWAYS — Kalman filter needs every frame

crossed_in, crossed_out = line_zone.trigger(detections)
count_in  += int(crossed_in.sum())
count_out += int(crossed_out.sum())
# Cumulative totals also available on: line_zone.in_count, line_zone.out_count
```

### Count reset
ByteTrack maintains internal track state. When the operator presses `R`, reset counters AND reinitialise BOTH `ByteTrack` AND `LineZone` — LineZone holds per-track crossing state that must also be cleared.

```python
count_in  = 0
count_out = 0
tracker   = sv.ByteTrack(track_buffer=45)   # fresh — clears all track history
line_zone = sv.LineZone(start=..., end=...)  # fresh — clears per-track crossing state
```

### ByteTrack call frequency
ByteTrack **must be called on every frame without exception**, even frames where YOLO inference was skipped. Skipping a call causes the internal Kalman filter to diverge and track IDs to be lost. On frames without inference, pass `sv.Detections.empty()` — ByteTrack handles this gracefully and advances its internal frame counter.

In this architecture, YOLO runs on every decoded frame (no skip), so this is not a concern unless inference is ever rate-limited in a future optimisation.

---

## 4. Alternatives Considered

| Decision | Chosen | Rejected | Reason |
|---|---|---|---|
| Inference runtime | TensorRT FP16 (with CUDA fallback) | ONNX Runtime | TRT has best latency on NVIDIA; ultralytics native support |
| Threading model | Reader + Inference + Main threads | Single-thread loop | Single thread forces RTSP decode to wait for inference |
| Frame sharing | Lock + slot | Queue(maxsize=1) | Simpler; queue adds ~1µs and same effective behaviour |
| Display transport | cv2.imshow (local window) | Flask MJPEG | MJPEG adds encode+HTTP buffering latency; local window is zero-overhead |
| Model size | yolov8n (TRT) | yolov8m | yolov8n at imgsz=320 TRT is sufficient accuracy for entrance counting; yolov8m adds ~3× inference time for marginal gain at this resolution |
