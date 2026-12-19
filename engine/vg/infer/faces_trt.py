"""YuNet and SFace on the graphics card, through TensorRT.

This file changes WHERE the two face networks run and nothing else. It copies
OpenCV's own pre- and post-processing step by step (padding, colour order, box
decoding, NMS), so `detect_raw` returns the same 15-number rows as
`cv2.FaceDetectorYN.detect` and `feature` returns the same 128 numbers as
`cv2.FaceRecognizerSF.feature`. Alignment stays in OpenCV: it is a picture
warp, not a neural net. SFace is the same model, so nothing is re-enrolled;
`engine/tools/compare_faces_gpu.py` measures how close FP16 stays.

Two kinds of copies are made from the .onnx files in `models/` (which are never
changed) and kept in `models/tensorrt/`:

  * YuNet's file is fixed at 640x640. The copy leaves height and width open, so
    the network sees the camera's own frame size and a far face keeps its
    pixels. YuNet is all convolutions, so any size works.
  * FP16 copies hold the same weights as 16-bit numbers. TensorRT 11 has no
    "use FP16" switch, so the copy itself carries the precision and the engine
    is built STRONGLY_TYPED. TensorRT 10 (the Jetson) accepts the same thing.

Engines are built on first start and reused. An engine only runs on the card
and TensorRT version that built it, so both are in the file name, along with a
fingerprint of the weights: an engine copied from another machine, or built
from other weights, is never found, so never loaded.

Only APIs that exist in TensorRT 10.3 and 11 are used. Everything that can go
wrong raises; `faces.py` turns every raise into "stay on the processor, and
say why".
"""

from __future__ import annotations

import copy
import hashlib
import importlib
import logging
import os
import threading
import time
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

log = logging.getLogger(__name__)

REPO_DIR = Path(__file__).resolve().parents[3]
CACHE_DIR = REPO_DIR / "models" / "tensorrt"

PRECISIONS = ("fp32", "fp16")

# YuNet's input-size range, (height, width). The engine is tuned for the
# "best" size, 720p padded to a multiple of 32.
YUNET_MIN = (32, 32)
YUNET_BEST = (736, 1280)
# The largest frame the engine takes. A TensorRT context reserves memory for
# the biggest shape in its range whatever frame really runs, so this is the
# camera's 1080p (padded to a multiple of 32), not 4K. A bigger frame is not
# an error: `supports` says no and the caller uses OpenCV for that picture.
# `VG_FACE_YUNET_MAX=2176x3840` raises it on a box that has the memory.
YUNET_MAX_DEFAULT = (1088, 1920)


def yunet_max() -> tuple[int, int]:
    """(height, width) ceiling, from the environment or the default."""
    raw = os.environ.get("VG_FACE_YUNET_MAX", "").lower().replace(" ", "")
    if raw:
        try:
            w, h = (int(part) for part in raw.split("x"))
            if h >= YUNET_BEST[0] and w >= YUNET_BEST[1]:
                return ((h - 1) // 32 + 1) * 32, ((w - 1) // 32 + 1) * 32
        except ValueError:
            pass
        log.warning("VG_FACE_YUNET_MAX=%r is not WxH of at least %dx%d; using %dx%d",
                    raw, YUNET_BEST[1], YUNET_BEST[0], YUNET_MAX_DEFAULT[1], YUNET_MAX_DEFAULT[0])
    return YUNET_MAX_DEFAULT
YUNET_STRIDES = (8, 16, 32)
SELF_CHECK_COSINE = 0.99


# --------------------------------------------------------------------------- ONNX copies

def _flexible_yunet(model):
    """YuNet with height and width left open (batch 1, 3 colours)."""
    m = copy.deepcopy(model)
    dims = m.graph.input[0].type.tensor_type.shape.dim
    dims[2].ClearField("dim_value")
    dims[2].dim_param = "height"
    dims[3].ClearField("dim_value")
    dims[3].dim_param = "width"
    for out in m.graph.output:
        dim = out.type.tensor_type.shape.dim[1]
        dim.ClearField("dim_value")
        dim.dim_param = "cells"
    del m.graph.value_info[:]
    return m


def _without_weight_inputs(model):
    """Old ONNX files (SFace) also list every weight as an input; TensorRT
    wants only the data."""
    m = copy.deepcopy(model)
    weights = {w.name for w in m.graph.initializer}
    keep = [i for i in m.graph.input if i.name not in weights]
    del m.graph.input[:]
    m.graph.input.extend(keep)
    return m


def _half(model):
    """Same network with 16-bit weights. Inputs and outputs stay 32-bit (a
    cast sits just inside each), so the calling code does not change. Resize's
    scale factors must stay 32-bit by the ONNX rules."""
    import onnx
    from onnx import TensorProto, helper, numpy_helper

    m = copy.deepcopy(model)
    g = m.graph
    keep32 = set()
    for node in g.node:
        if node.op_type == "Resize":
            keep32.update(node.input[1:])
    for i, w in enumerate(g.initializer):
        if w.data_type == TensorProto.FLOAT and w.name not in keep32:
            arr = numpy_helper.to_array(w).astype(np.float16)
            g.initializer[i].CopyFrom(numpy_helper.from_array(arr, w.name))

    casts_in = []
    for inp in g.input:
        if inp.type.tensor_type.elem_type != TensorProto.FLOAT:
            continue
        half = inp.name + "__fp16"
        for node in g.node:
            for k, name in enumerate(node.input):
                if name == inp.name:
                    node.input[k] = half
        casts_in.append(helper.make_node("Cast", [inp.name], [half], to=TensorProto.FLOAT16))

    casts_out = []
    for out in g.output:
        half = out.name + "__fp16"
        for node in g.node:
            for k, name in enumerate(node.output):
                if name == out.name:
                    node.output[k] = half
        casts_out.append(helper.make_node("Cast", [half], [out.name], to=TensorProto.FLOAT))

    nodes = casts_in + list(g.node) + casts_out
    del g.node[:]
    g.node.extend(nodes)
    del g.value_info[:]
    onnx.checker.check_model(m)
    return m


def _fingerprint(path: Path) -> str:
    """Eight characters that change when the weights file changes."""
    digest = hashlib.sha1()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()[:8]


def _write_atomically(path: Path, data: bytes) -> None:
    """A build killed half way must not leave a file that looks finished."""
    part = path.with_name(path.name + ".part")
    part.write_bytes(data)
    part.replace(path)


def onnx_copy(which: str, weights: Path, precision: str, cache: Path = CACHE_DIR) -> Path:
    """Path of the TensorRT-ready copy of 'yunet' or 'sface', made if needed."""
    import onnx

    cache.mkdir(parents=True, exist_ok=True)
    out = cache / f"{which}_{precision}_{_fingerprint(weights)}.onnx"
    if out.is_file():
        return out
    model = onnx.load(str(weights))
    model = _flexible_yunet(model) if which == "yunet" else _without_weight_inputs(model)
    if precision == "fp16":
        model = _half(model)
    _write_atomically(out, model.SerializeToString())
    return out


# --------------------------------------------------------------------------- engines

_LOGGER = None


def _logger():
    """TensorRT wants one logger for the whole program."""
    global _LOGGER
    if _LOGGER is None:
        import tensorrt as trt
        _LOGGER = trt.Logger(trt.Logger.ERROR)
    return _LOGGER


def gpu_tag() -> str:
    """The card and TensorRT version an engine is only good for."""
    import tensorrt as trt
    import torch

    name = torch.cuda.get_device_name(0)
    major, minor = torch.cuda.get_device_capability(0)
    keep = "".join(ch if ch.isalnum() else "-" for ch in name).strip("-")
    return f"{keep}_sm{major}{minor}_trt{trt.__version__}"


def engine_file(which: str, weights: Path, precision: str, cache: Path = CACHE_DIR) -> Path:
    # YuNet's size range is part of what was built, so it is part of the name.
    shape = "" if which != "yunet" else "_{}x{}".format(*yunet_max()[::-1])
    return cache / f"{which}_{precision}_{_fingerprint(weights)}{shape}_{gpu_tag()}.engine"


def build_engine(which: str, weights: Path, precision: str,
                 cache: Path = CACHE_DIR) -> tuple[Path, float]:
    """Build (or reuse) the engine for one model. Returns (path, seconds spent
    building); the seconds are 0 when an engine was already there."""
    import tensorrt as trt

    path = engine_file(which, weights, precision, cache)
    if path.is_file():
        return path, 0.0
    source = onnx_copy(which, weights, precision, cache)
    log.info("building the TensorRT %s %s engine (first start only)...", which, precision)
    started = time.monotonic()
    logger = _logger()
    builder = trt.Builder(logger)
    flags = 1 << int(trt.NetworkDefinitionCreationFlag.STRONGLY_TYPED)
    network = builder.create_network(flags)
    parser = trt.OnnxParser(network, logger)
    if not parser.parse(source.read_bytes()):
        errors = "; ".join(str(parser.get_error(i)) for i in range(parser.num_errors))
        raise RuntimeError(f"TensorRT could not read {source.name}: {errors}")
    config = builder.create_builder_config()
    config.set_memory_pool_limit(trt.MemoryPoolType.WORKSPACE, 1 << 28)   # 256 MiB: small networks
    if which == "yunet":
        profile = builder.create_optimization_profile()
        name = network.get_input(0).name
        profile.set_shape(name, (1, 3, *YUNET_MIN), (1, 3, *YUNET_BEST), (1, 3, *yunet_max()))
        config.add_optimization_profile(profile)
    plan = builder.build_serialized_network(network, config)
    if plan is None:
        raise RuntimeError(f"TensorRT could not build the {which} {precision} engine.")
    _write_atomically(path, bytes(plan))
    seconds = time.monotonic() - started
    log.info("TensorRT %s %s engine built in %.0f s -> %s", which, precision, seconds, path.name)
    return path, seconds


class _Runner:
    """One TensorRT engine, with torch tensors as its memory on the card.

    One execution context is not safe to share between threads, and the face
    detector is shared by every camera's worker, so `run` is one locked step.
    """

    def __init__(self, path: Path) -> None:
        import tensorrt as trt
        import torch

        self.torch = torch
        self.trt = trt
        engine = trt.Runtime(_logger()).deserialize_cuda_engine(path.read_bytes())
        if engine is None:
            raise RuntimeError(f"TensorRT could not load {path.name}.")
        self.engine = engine
        self.context = engine.create_execution_context()
        # What this engine keeps on the card, for the log: the box shares the
        # card with the person model and Ask.
        size = getattr(engine, "device_memory_size_v2", None) \
            or getattr(engine, "device_memory_size", 0)
        self.memory_mib = (size if isinstance(size, int) else 0) / (1 << 20)
        log.info("TensorRT engine %s holds %.0f MiB of activation memory",
                 path.name, self.memory_mib)
        names = [engine.get_tensor_name(i) for i in range(engine.num_io_tensors)]
        self.inputs = [n for n in names if engine.get_tensor_mode(n) == trt.TensorIOMode.INPUT]
        self.outputs = [n for n in names if engine.get_tensor_mode(n) == trt.TensorIOMode.OUTPUT]
        self.stream = torch.cuda.Stream()
        self._lock = threading.Lock()
        self._shape = None
        self._out: dict[str, object] = {}

    def run(self, tensor) -> dict[str, np.ndarray]:
        """tensor: a float32 CUDA tensor shaped like the engine's input."""
        torch = self.torch
        name = self.inputs[0]
        shape = tuple(tensor.shape)
        with self._lock:
            if shape != self._shape:
                self.context.set_input_shape(name, shape)
                self._out = {
                    n: torch.empty(tuple(self.context.get_tensor_shape(n)),
                                   dtype=torch.float32, device="cuda")
                    for n in self.outputs
                }
                self._shape = shape
            self.stream.wait_stream(torch.cuda.current_stream())
            self.context.set_tensor_address(name, tensor.data_ptr())
            for n, buf in self._out.items():
                self.context.set_tensor_address(n, buf.data_ptr())
            if not self.context.execute_async_v3(self.stream.cuda_stream):
                raise RuntimeError("TensorRT failed to run.")
            self.stream.synchronize()
            return {n: buf.cpu().numpy() for n, buf in self._out.items()}


def available() -> str | None:
    """None when TensorRT and a CUDA card can be used; otherwise the reason
    they cannot, in words fit for System Health."""
    try:
        importlib.import_module("tensorrt")
    except Exception as exc:  # ImportError, or a broken install
        return f"TensorRT is not installed ({exc.__class__.__name__})"
    try:
        import torch
    except Exception as exc:
        return f"PyTorch is not installed ({exc.__class__.__name__})"
    try:
        if not torch.cuda.is_available():
            return "no CUDA graphics card is available"
    except Exception as exc:
        return f"the graphics card could not be asked ({exc.__class__.__name__})"
    return None


class TrtFaces:
    """YuNet + SFace on the graphics card, with OpenCV's exact pre/post-processing."""

    def __init__(self, yunet_weights: Path, sface_weights: Path, precision: str = "fp16",
                 cache: Path = CACHE_DIR,
                 say: Callable[[str], None] = lambda text: None) -> None:
        if precision not in PRECISIONS:
            raise ValueError(f"precision must be one of {PRECISIONS}, got {precision!r}")
        why = available()
        if why:
            raise RuntimeError(why)
        import torch

        self.torch = torch
        self.precision = precision
        self.build_seconds = 0.0
        self.sface_weights = Path(sface_weights)
        self.yunet = self._load("yunet", yunet_weights, cache, say)
        self.sface = self._load("sface", sface_weights, cache, say)
        self._self_check()

    def _load(self, which: str, weights: Path, cache: Path, say) -> _Runner:
        path, seconds = build_engine(which, weights, self.precision, cache)
        self.build_seconds += seconds
        try:
            return _Runner(path)
        except Exception:
            # A file that will not load was probably cut short or is from
            # another driver. Remove it and build once more.
            path.unlink(missing_ok=True)
            path, seconds = build_engine(which, weights, self.precision, cache)
            self.build_seconds += seconds
            return _Runner(path)

    def _self_check(self) -> None:
        """Run each network once, so a wrong output shape fails now, at
        start-up, rather than as a wrong answer on the first real picture."""
        self.detect_raw(np.zeros((96, 128, 3), dtype=np.uint8), 0.7, 0.3, 5000)
        vector = self.feature(np.full((112, 112, 3), 127, dtype=np.uint8))
        if vector.shape != (1, 128) or not np.all(np.isfinite(vector)):
            raise RuntimeError(f"SFace gave {vector.shape}, not (1, 128) finite numbers.")
        # Same picture through OpenCV: a build that runs but gives different
        # numbers (another TensorRT or card) must not be trusted, because
        # enrolled faces would stop matching. A loose bar on purpose: the real
        # one is `compare_faces_gpu.py`; this only catches a broken build.
        rng = np.random.default_rng(7)
        probe = cv2.GaussianBlur(rng.integers(0, 256, (112, 112, 3), dtype=np.uint8), (0, 0), 6)
        probe = cv2.normalize(probe, None, 0, 255, cv2.NORM_MINMAX)
        ref = np.asarray(cv2.FaceRecognizerSF.create(str(self.sface_weights), "").feature(probe),
                         dtype=np.float32).reshape(-1)
        got = self.feature(probe).reshape(-1)
        cosine = float(ref @ got / (np.linalg.norm(ref) * np.linalg.norm(got) + 1e-12))
        if cosine < SELF_CHECK_COSINE:
            raise RuntimeError(
                f"SFace on the card disagrees with OpenCV (cosine {cosine:.3f}, "
                f"needs {SELF_CHECK_COSINE}); not trusted.")
        log.info("TensorRT self-check: SFace cosine to OpenCV %.4f", cosine)

    @staticmethod
    def supports(height: int, width: int) -> bool:
        top = yunet_max()
        return (YUNET_MIN[0] <= height <= top[0]
                and YUNET_MIN[1] <= width <= top[1])

    # OpenCV FaceDetectorYN: pad right/bottom with black to a multiple of 32,
    # feed the BGR pixels as they are (0..255, no mean, no colour swap),
    # decode, then NMS.
    def detect_raw(self, frame: np.ndarray, score_threshold: float,
                   nms_threshold: float, top_k: int) -> np.ndarray | None:
        torch = self.torch
        h, w = frame.shape[:2]
        if not self.supports(h, w):
            raise ValueError(f"A {w}x{h} picture is outside what the engine takes.")
        pad_h = ((h - 1) // 32 + 1) * 32
        pad_w = ((w - 1) // 32 + 1) * 32
        pixels = torch.from_numpy(np.ascontiguousarray(frame)).to("cuda", non_blocking=True)
        blob = torch.zeros((1, 3, pad_h, pad_w), dtype=torch.float32, device="cuda")
        blob[0, :, :h, :w] = pixels.permute(2, 0, 1).float()
        out = self.yunet.run(blob)

        rows, boxes, scores = [], [], []
        for stride in YUNET_STRIDES:
            cols, nrows = pad_w // stride, pad_h // stride
            cls = np.clip(out[f"cls_{stride}"].reshape(-1), 0, 1)
            obj = np.clip(out[f"obj_{stride}"].reshape(-1), 0, 1)
            if cls.size != nrows * cols:
                raise RuntimeError(
                    f"YuNet gave {cls.size} cells at stride {stride}, expected {nrows * cols}.")
            score = np.sqrt(cls * obj)
            keep = np.nonzero(score >= score_threshold)[0]
            if keep.size == 0:
                continue
            bbox = out[f"bbox_{stride}"].reshape(-1, 4)[keep]
            kps = out[f"kps_{stride}"].reshape(-1, 10)[keep]
            c = (keep % cols).astype(np.float32)
            r = (keep // cols).astype(np.float32)
            cx = (c + bbox[:, 0]) * stride
            cy = (r + bbox[:, 1]) * stride
            bw = np.exp(bbox[:, 2]) * stride
            bh = np.exp(bbox[:, 3]) * stride
            x1, y1 = cx - bw / 2, cy - bh / 2
            marks = np.empty((keep.size, 10), dtype=np.float32)
            marks[:, 0::2] = (kps[:, 0::2] + c[:, None]) * stride
            marks[:, 1::2] = (kps[:, 1::2] + r[:, None]) * stride
            rows.append(np.column_stack([x1, y1, bw, bh, marks, score[keep]]).astype(np.float32))
            # OpenCV hands NMS whole-pixel boxes (Rect2i), so do the same.
            boxes.extend([int(a), int(b), int(cw), int(ch)] for a, b, cw, ch in zip(x1, y1, bw, bh))
            scores.extend(score[keep].tolist())
        if not rows:
            return None
        allrows = np.concatenate(rows)
        picked = cv2.dnn.NMSBoxes(boxes, scores, score_threshold, nms_threshold, top_k=top_k)
        if len(picked) == 0:
            return None
        return allrows[np.asarray(picked).reshape(-1)]

    # OpenCV FaceRecognizerSF.feature: blobFromImage(aligned, 1, 112x112, no
    # mean, swapRB=True) - the network itself subtracts 127.5 and divides by 128.
    def feature(self, aligned: np.ndarray) -> np.ndarray:
        torch = self.torch
        if aligned.shape[:2] != (112, 112):
            aligned = cv2.resize(aligned, (112, 112))
        rgb = np.ascontiguousarray(aligned[:, :, ::-1])
        blob = torch.from_numpy(rgb).to("cuda").permute(2, 0, 1).float().unsqueeze(0).contiguous()
        out = self.sface.run(blob)
        return next(iter(out.values())).reshape(1, -1)
