"""When `build_engines.py` builds FP16 and when it falls back to FP32.

Regression: the first production Jetson (TensorRT 10.3) built every engine
FP32 because the check demanded NVIDIA `modelopt`, which only TensorRT 11
needs. TensorRT 10 has its own FP16 builder flag.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "tools" / "build_engines.py"


def _tool():
    spec = importlib.util.spec_from_file_location("build_engines_under_test", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_tensorrt_10_builds_fp16_without_modelopt():
    assert _tool().fp16_available(trt_major=10, modelopt=False) is True


def test_older_tensorrt_builds_fp16_without_modelopt():
    assert _tool().fp16_available(trt_major=8, modelopt=False) is True


def test_tensorrt_11_needs_modelopt_for_fp16():
    tool = _tool()
    assert tool.fp16_available(trt_major=11, modelopt=False) is False
    assert tool.fp16_available(trt_major=11, modelopt=True) is True


def test_unknown_tensorrt_version_is_treated_as_11():
    tool = _tool()
    tool._tensorrt_major = lambda: None
    assert tool.fp16_available(modelopt=False) is False
    assert tool.fp16_available(modelopt=True) is True
