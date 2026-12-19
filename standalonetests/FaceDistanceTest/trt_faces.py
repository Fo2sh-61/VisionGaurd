"""The same two face models (YuNet + SFace) run on the graphics card through TensorRT.

Not in VisionGuard: VisionGuard runs both models on the processor through OpenCV.
This file exists to answer one question - does the graphics card name faces as well
as the processor does? - so it copies OpenCV's own pre- and post-processing step by
step (padding, colour order, box decoding, NMS) and changes only where the network runs.

Nothing is downloaded and no other model is used. The two .onnx files in models/ are
read, never changed. TensorRT needs two kinds of copies, kept in models/tensorrt/:

  * YuNet's file is fixed at 640x640. The copy lets the input size follow the camera
    picture (1280x720 here), so far faces stay as many pixels as on the processor.
    The weights are untouched; YuNet is all convolutions, so any size works.
  * FP16 ("half precision") copies store the same weights as 16-bit numbers. TensorRT 11
    has no "use FP16" switch any more, so the copy itself carries the precision.

The engines are built on first use (about a minute for SFace) and reused after that.
An engine only runs on the graphics card and TensorRT version that built it, so the
file name carries both.
"""

from __future__ import annotations

import copy
import time
from pathlib import Path

import cv2
import numpy as np

MODELS_DIR = Path(__file__).resolve().parent / "models"
YUNET_FILE = MODELS_DIR / "face_detection_yunet_2023mar.onnx"
SFACE_FILE = MODELS_DIR / "face_recognition_sface_2021dec.onnx"
CACHE_DIR = MODELS_DIR / "tensorrt"

PRECISIONS = ("fp32", "fp16")

# YuNet's input-size range. The engine is tuned for the "best" size.
YUNET_MIN = (32, 32)              # (height, width)
YUNET_BEST = (736, 1280)          # 720p padded to a multiple of 32
YUNET_MAX = (2176, 3840)          # 4K
YUNET_STRIDES = (8, 16, 32)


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
    """Old ONNX files (SFace) also list every weight as an input; TensorRT wants only data."""
    m = copy.deepcopy(model)
    weights = {w.name for w in m.graph.initializer}
    keep = [i for i in m.graph.input if i.name not in weights]
    del m.graph.input[:]
    m.graph.input.extend(keep)
    return m


def _half(model):
    """Same network with 16-bit weights. Inputs and outputs stay 32-bit (a cast sits just
    inside each), so the calling code does not change. Resize's scale factors must stay
    32-bit by the ONNX rules."""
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


def onnx_copy(which: str, precision: str) -> Path:
    """Path of the TensorRT-ready copy of 'yunet' or 'sface', making it if needed."""
    import onnx

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    out = CACHE_DIR / f"{which}_{precision}.onnx"
    if out.is_file():
        return out
    if which == "yunet":
        model = _flexible_yunet(onnx.load(str(YUNET_FILE)))
    else:
        model = _without_weight_inputs(onnx.load(str(SFACE_FILE)))
    if precision == "fp16":
        model = _half(model)
    onnx.save(model, str(out))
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


def _gpu_tag() -> str:
    import tensorrt as trt
    import torch

    name = torch.cuda.get_device_name(0)
    keep = "".join(ch if ch.isalnum() else "-" for ch in name).strip("-")
    return f"{keep}_trt{trt.__version__}"


def engine_file(which: str, precision: str) -> Path:
    return CACHE_DIR / f"{which}_{precision}_{_gpu_tag()}.engine"


def build_engine(which: str, precision: str, say=print) -> Path:
    """Build (or reuse) the TensorRT engine for one model at one precision."""
    import tensorrt as trt

    path = engine_file(which, precision)
    if path.is_file():
        return path
    source = onnx_copy(which, precision)
    say(f"Building the TensorRT {which} {precision} engine (first time only)...")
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
    config.set_memory_pool_limit(trt.MemoryPoolType.WORKSPACE, 1 << 30)
    if which == "yunet":
        profile = builder.create_optimization_profile()
        name = network.get_input(0).name
        profile.set_shape(name, (1, 3, *YUNET_MIN), (1, 3, *YUNET_BEST), (1, 3, *YUNET_MAX))
        config.add_optimization_profile(profile)
    plan = builder.build_serialized_network(network, config)
    if plan is None:
        raise RuntimeError(f"TensorRT could not build the {which} {precision} engine.")
    path.write_bytes(bytes(plan))
    say(f"  built in {time.monotonic() - started:.0f} s -> {path.name}")
    return path


class _Runner:
    """One TensorRT engine with torch tensors as its memory on the graphics card."""

    def __init__(self, path: Path) -> None:
        import tensorrt as trt
        import torch

        self.torch = torch
        self.trt = trt
        self.engine = trt.Runtime(_logger()).deserialize_cuda_engine(
            path.read_bytes())
        self.context = self.engine.create_execution_context()
        names = [self.engine.get_tensor_name(i) for i in range(self.engine.num_io_tensors)]
        self.inputs = [n for n in names if self.engine.get_tensor_mode(n) == trt.TensorIOMode.INPUT]
        self.outputs = [n for n in names if self.engine.get_tensor_mode(n) == trt.TensorIOMode.OUTPUT]
        self.stream = torch.cuda.Stream()
        self._shape = None
        self._out: dict[str, object] = {}

    def run(self, tensor) -> dict[str, np.ndarray]:
        """tensor: a float32 CUDA tensor shaped like the engine's input."""
        torch = self.torch
        name = self.inputs[0]
        shape = tuple(tensor.shape)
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


class TrtFaces:
    """YuNet + SFace on the graphics card, with OpenCV's exact pre/post-processing.

    detect_raw(frame) returns the same 15-number rows as cv2.FaceDetectorYN.detect;
    feature(aligned) returns the same 128 numbers as cv2.FaceRecognizerSF.feature.
    """

    def __init__(self, precision: str, score_threshold: float, nms_threshold: float,
                 top_k: int, say=print) -> None:
        if precision not in PRECISIONS:
            raise ValueError(f"precision must be one of {PRECISIONS}")
        import torch

        if not torch.cuda.is_available():
            raise RuntimeError("No CUDA graphics card is available to PyTorch.")
        self.torch = torch
        self.precision = precision
        self.score_threshold = score_threshold
        self.nms_threshold = nms_threshold
        self.top_k = top_k
        self.yunet = _Runner(build_engine("yunet", precision, say))
        self.sface = _Runner(build_engine("sface", precision, say))

    # OpenCV FaceDetectorYN: pad right/bottom with black to a multiple of 32, feed the
    # BGR pixels as they are (0..255, no mean, no colour swap), decode, then NMS.
    def detect_raw(self, frame: np.ndarray) -> np.ndarray | None:
        torch = self.torch
        h, w = frame.shape[:2]
        if h > YUNET_MAX[0] or w > YUNET_MAX[1]:
            raise ValueError(f"Picture {w}x{h} is bigger than the engine allows (4K).")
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
            score = np.sqrt(cls * obj)
            keep = np.nonzero(score >= self.score_threshold)[0]
            if keep.size == 0:
                continue
            bbox = out[f"bbox_{stride}"].reshape(-1, 4)[keep]
            kps = out[f"kps_{stride}"].reshape(-1, 10)[keep]
            c = (keep % cols).astype(np.float32)
            r = (keep // cols).astype(np.float32)
            assert nrows * cols == cls.size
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
        picked = cv2.dnn.NMSBoxes(boxes, scores, self.score_threshold, self.nms_threshold,
                                  top_k=self.top_k)
        if len(picked) == 0:
            return None
        return allrows[np.asarray(picked).reshape(-1)]

    # OpenCV FaceRecognizerSF.feature: blobFromImage(aligned, 1, 112x112, no mean,
    # swapRB=True) - the network itself subtracts 127.5 and divides by 128.
    def feature(self, aligned: np.ndarray) -> np.ndarray:
        torch = self.torch
        if aligned.shape[:2] != (112, 112):
            aligned = cv2.resize(aligned, (112, 112))
        rgb = np.ascontiguousarray(aligned[:, :, ::-1])
        blob = torch.from_numpy(rgb).to("cuda").permute(2, 0, 1).float().unsqueeze(0).contiguous()
        out = self.sface.run(blob)
        return next(iter(out.values())).reshape(1, -1)
