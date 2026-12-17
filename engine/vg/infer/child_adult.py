"""Child or adult - the chance that a person crop is a child.

The model is the owner's hand-over (16 Dec 2026): Google SigLIP2 base (vision half,
Apache-2.0) plus a small taught step, folded into one ONNX file with FP16 inside and
FP32 in and out. Give it one person's box cut from the camera picture; it returns the
chance (0 to 1) that the person is a child. It does not find people and it is not an
age. See `models/README.md` for what it was taught on and where it is weak.

GPU only. There is no CPU path on purpose (owner, 16 Dec): if the engine cannot be
built or loaded, `ready` stays False and `reason` says why in plain words, and every
read answers None. Nothing is ever guessed.

TensorRT 11 has no FP16 switch: the precision comes from the ONNX, so the engine is
built *strongly typed*. The engine file is a build artifact for one GPU and one
TensorRT version, so it sits beside the ONNX with both in its name and is rebuilt on
whatever machine runs it (about 30 s on an RTX 2080). It is git-ignored.

Pre-processing must match the SigLIP processor exactly: BGR to RGB, Pillow BILINEAR
resize to 224x224, scale to -1..1. OpenCV's own resize differs by up to 0.11 in the
answer, so it is not used.
"""

from __future__ import annotations

import logging
import math
import re
import threading
from pathlib import Path
from typing import Sequence

import numpy as np

log = logging.getLogger(__name__)

#: The model's own input size.
SIZE = 224
#: A crop smaller than this on either side is not read at all.
MIN_SIDE = 24
#: Reads that may fail in a row before the reader switches itself off. One hiccup
#: (a moment of GPU memory pressure) must not cost the feature until restart.
MAX_FAILURES = 3
#: The largest batch the engine accepts (its optimisation profile).
MAX_BATCH = 32
_OPT_BATCH = 8

_INPUT = "pixels"
_OUTPUT = "child"


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "gpu"


def engine_file_for(onnx: Path, trt_version: str, gpu_name: str) -> Path:
    """Where the engine for this model, TensorRT version and GPU lives."""
    return onnx.with_name(f"{onnx.stem}.trt{trt_version}.{_slug(gpu_name)}.engine")


def _readable(crop) -> bool:
    """A crop worth reading: a picture of three colours, at least MIN_SIDE a side."""
    if crop is None:
        return False
    shape = getattr(crop, "shape", None)
    if shape is None or len(shape) != 3 or shape[2] != 3:
        return False
    return shape[0] >= MIN_SIDE and shape[1] >= MIN_SIDE


def preprocess(crop_bgr: np.ndarray) -> np.ndarray:
    """One crop to the model's input: (3, 224, 224) float32 in -1..1."""
    import cv2
    from PIL import Image

    rgb = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2RGB)
    small = np.asarray(Image.fromarray(rgb).resize((SIZE, SIZE), Image.BILINEAR))
    return (small.astype(np.float32) / 127.5 - 1.0).transpose(2, 0, 1)


class ChildAdultReader:
    """Reads person crops on the GPU. Build with the model's `ModelConfig`.

        reader = ChildAdultReader(cfg.models["child_adult"])
        reader.start()                       # returns at once; builds in a thread
        reader.ready, reader.reason          # False, "starting"  ...  True, None
        reader.chances([crop, crop])         # [0.02, 0.97]; None where not read

    `chances` is safe to call from any thread, and before `start()` or while the
    engine is still building it simply answers None for every crop.
    """

    def __init__(self, model) -> None:
        self.model = model
        self.onnx = Path(model.weights)
        self.version = getattr(model, "version", "unversioned")
        self.engine_file: Path | None = None
        self._state = threading.Lock()   # guards _ready / _reason
        self._run_lock = threading.Lock()  # one execute at a time
        self._ready = False
        self._reason: str | None = "starting"
        self._thread: threading.Thread | None = None
        self._failures = 0               # reads that failed in a row
        # Set by the loader (GPU objects).
        self._context = None
        self._stream = None
        self._in = None
        self._out = None

    # ------------------------------------------------------------------ state

    @property
    def ready(self) -> bool:
        with self._state:
            return self._ready

    @property
    def reason(self) -> str | None:
        """None when ready; otherwise one plain sentence saying why not."""
        with self._state:
            return None if self._ready else self._reason

    def _set(self, ready: bool, reason: str | None) -> None:
        with self._state:
            self._ready, self._reason = ready, reason

    # ------------------------------------------------------------------ start

    def start(self) -> None:
        """Build or load the engine in the background. Safe to call twice."""
        with self._state:
            if self._thread is not None:
                return
            self._thread = threading.Thread(
                target=self._load, name="child-adult-load", daemon=True)
            self._thread.start()

    def wait(self, timeout: float | None = None) -> bool:
        """Block until loading has finished (tests, tools). Returns `ready`."""
        with self._state:
            thread = self._thread
        if thread is not None and thread.ident is not None:
            thread.join(timeout)
        return self.ready

    def _load(self) -> None:
        try:
            problem = self._check_prerequisites()
            if problem:
                self._set(False, problem)
                return
            self._load_engine()
            self._set(True, None)
            log.info("child/adult reader ready (%s)", self.engine_file)
        except Exception as exc:  # noqa: BLE001 - say it in the UI, not only the log
            log.exception("child/adult reader could not start")
            self._set(False, f"could not build: {_short(exc)}")

    def _check_prerequisites(self) -> str | None:
        if not self.onnx.is_file():
            return f"model file missing: {self.onnx}"
        from vg.infer.shared import tensorrt_available

        if not tensorrt_available():
            return "needs the GPU (TensorRT is not available on this box)"
        try:
            import torch
        except Exception:
            return "needs the GPU (torch is not available on this box)"
        if not torch.cuda.is_available():
            return "needs the GPU (no CUDA GPU found on this box)"
        return None

    def _load_engine(self) -> None:
        import tensorrt as trt
        import torch

        gpu = torch.cuda.get_device_name(0)
        self.engine_file = engine_file_for(self.onnx, trt.__version__, gpu)
        logger = trt.Logger(trt.Logger.WARNING)

        if not self.engine_file.is_file():
            self._build(trt, logger)

        runtime = trt.Runtime(logger)
        engine = runtime.deserialize_cuda_engine(self.engine_file.read_bytes())
        if engine is None:
            # A file from another card or an interrupted build: drop it and rebuild once.
            self.engine_file.unlink(missing_ok=True)
            self._build(trt, logger)
            engine = runtime.deserialize_cuda_engine(self.engine_file.read_bytes())
        if engine is None:
            raise RuntimeError("TensorRT could not load the engine")
        if engine.get_tensor_dtype(_OUTPUT) != trt.DataType.FLOAT:
            raise RuntimeError("the engine's answer is not a 32-bit number")

        self._runtime, self._engine = runtime, engine  # keep alive
        self._context = engine.create_execution_context()
        self._stream = torch.cuda.Stream()
        self._in = torch.empty((MAX_BATCH, 3, SIZE, SIZE), device="cuda", dtype=torch.float32)
        self._out = torch.empty((MAX_BATCH,), device="cuda", dtype=torch.float32)
        # First call allocates; do it now, not on the first person.
        self._execute(np.zeros((1, 3, SIZE, SIZE), dtype=np.float32))

    def _build(self, trt, logger) -> None:
        log.info("building the child/adult engine (one-off, about 30 s)")
        builder = trt.Builder(logger)
        flag = 1 << int(trt.NetworkDefinitionCreationFlag.STRONGLY_TYPED)
        network = builder.create_network(flag)
        parser = trt.OnnxParser(network, logger)
        if not parser.parse_from_file(str(self.onnx)):
            errors = "; ".join(str(parser.get_error(i)) for i in range(parser.num_errors))
            raise RuntimeError(f"TensorRT could not read the model: {errors}")
        config = builder.create_builder_config()
        config.set_memory_pool_limit(trt.MemoryPoolType.WORKSPACE, 2 << 30)
        profile = builder.create_optimization_profile()
        profile.set_shape(_INPUT, (1, 3, SIZE, SIZE), (_OPT_BATCH, 3, SIZE, SIZE),
                          (MAX_BATCH, 3, SIZE, SIZE))
        config.add_optimization_profile(profile)
        blob = builder.build_serialized_network(network, config)
        if blob is None:
            raise RuntimeError("TensorRT build returned nothing")
        part = self.engine_file.with_name(self.engine_file.name + ".part")
        part.write_bytes(bytes(blob))
        part.replace(self.engine_file)

    # ------------------------------------------------------------------ reading

    def chances(self, crops_bgr: Sequence[np.ndarray]) -> list[float | None]:
        """The chance each crop is a child (0 = adult, 1 = child), in the same order.

        None for a crop under 24 px on a side, and for every crop when the reader is
        not ready. Never raises: a failed read answers None, and MAX_FAILURES in a
        row turn the reader off with its reason, so the UI can say so.
        """
        crops = list(crops_bgr)
        out: list[float | None] = [None] * len(crops)
        if not crops or not self.ready:
            return out
        wanted = [i for i, c in enumerate(crops) if _readable(c)]
        for start in range(0, len(wanted), MAX_BATCH):
            ids = wanted[start:start + MAX_BATCH]
            try:
                batch = np.stack([preprocess(crops[i]) for i in ids])
                with self._run_lock:
                    values = self._execute(batch)
            except Exception as exc:  # noqa: BLE001
                log.exception("child/adult read failed")
                self._failures += 1
                if self._failures >= MAX_FAILURES:
                    self._set(False, f"stopped while reading: {_short(exc)}")
                return [None] * len(crops)
            self._failures = 0
            for i, v in zip(ids, values):
                number = float(v)
                if not math.isfinite(number):
                    # NaN or inf (an FP16 overflow): no read. Clamping would turn
                    # it into 0.0, which means "a sure adult".
                    continue
                out[i] = min(1.0, max(0.0, number))
        return out

    def _execute(self, batch: np.ndarray) -> np.ndarray:
        """Run one batch (N<=32, 3, 224, 224) on the GPU; returns N floats.

        The only method that touches the GPU, so tests replace it.
        """
        import torch

        n = int(batch.shape[0])
        with torch.cuda.stream(self._stream):
            self._in[:n].copy_(torch.from_numpy(np.ascontiguousarray(batch)))
            self._context.set_input_shape(_INPUT, (n, 3, SIZE, SIZE))
            self._context.set_tensor_address(_INPUT, self._in.data_ptr())
            self._context.set_tensor_address(_OUTPUT, self._out.data_ptr())
            if not self._context.execute_async_v3(self._stream.cuda_stream):
                raise RuntimeError("TensorRT refused to run")
            result = self._out[:n].cpu()  # copies on this stream, then waits
        self._stream.synchronize()
        return result.numpy().copy()


def _short(exc: BaseException) -> str:
    text = " ".join(str(exc).split()) or type(exc).__name__
    return text if len(text) <= 120 else text[:117] + "..."
