"""The face engine on the graphics card (spec 040).

Three kinds of test. Config and fallback tests run on every machine. The
equivalence test needs TensorRT, a CUDA card and a recording with a face in it,
and skips cleanly without any of them. The health test checks the honest
answer reaches System Health.

The settled rule: SFace stays, so nobody is re-enrolled. FP16 must give the
same vector for the same aligned face, to a cosine of 0.995 or better.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

from vg import config as vgconfig
from vg.infer import faces as F

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def _clean_face_state(monkeypatch):
    """Each test starts with no environment override and puts the module back."""
    monkeypatch.delenv("VG_FACE_DEVICE", raising=False)
    monkeypatch.delenv("VG_FACE_PRECISION", raising=False)
    saved = (F._settings.device, F._settings.precision, F._settings.background, F._current)
    yield
    F._settings.device, F._settings.precision, F._settings.background, F._current = saved


class TestConfig:
    def test_shipped_yaml_asks_for_auto_fp16(self):
        face = vgconfig.load(REPO / "engine" / "engine.yaml").models["face"]
        assert (face.device, face.precision) == ("auto", "fp16")

    def test_precision_and_device_are_checked(self):
        with pytest.raises(vgconfig.ConfigError, match="precision"):
            vgconfig.ModelConfig.parse("face", {"weights": "x.onnx", "precision": "int8"}, "m")
        with pytest.raises(vgconfig.ConfigError, match="device"):
            vgconfig.ModelConfig.parse("face", {"weights": "x.onnx", "device": "tpu"}, "m")
        ok = vgconfig.ModelConfig.parse("face", {"weights": "x.onnx", "device": "GPU",
                                                 "precision": "FP32"}, "m")
        assert (ok.device, ok.precision) == ("gpu", "fp32")

    def test_environment_beats_the_file(self, monkeypatch):
        F.configure("auto", "fp16")
        assert F._wanted() == ("auto", "fp16")
        monkeypatch.setenv("VG_FACE_DEVICE", "cpu")
        monkeypatch.setenv("VG_FACE_PRECISION", "fp32")
        assert F._wanted() == ("cpu", "fp32")

    def test_nonsense_falls_back_to_the_default(self, monkeypatch):
        monkeypatch.setenv("VG_FACE_DEVICE", "banana")
        monkeypatch.setenv("VG_FACE_PRECISION", "fp8")
        assert F._wanted() == ("auto", "fp16")

    def test_a_bare_pipeline_stays_on_the_processor(self):
        F._settings.device = "cpu"
        F.FacePipeline()
        assert F.current_path() == F.FacePath("cpu")


class TestFallback:
    def test_no_tensorrt_means_the_processor_with_a_reason(self, monkeypatch):
        monkeypatch.setitem(sys.modules, "tensorrt", None)    # import raises
        F.configure("auto", "fp16")
        pipeline = F.FacePipeline()
        path = F.current_path()
        assert not path.on_gpu and "TensorRT is not installed" in path.reason
        assert not path.fault          # a machine without a card is a fact, not a fault
        assert "Processor." in path.describe()
        # And it still works.
        assert pipeline.observe(np.zeros((240, 320, 3), np.uint8)) == []

    def test_asking_for_the_card_and_not_getting_it_is_a_fault(self, monkeypatch):
        monkeypatch.setitem(sys.modules, "tensorrt", None)
        F.configure("gpu", "fp16")
        F.FacePipeline()
        assert F.current_path().fault

    def test_a_build_error_falls_back(self, monkeypatch):
        from vg.infer import faces_trt

        def boom(*_a, **_k):
            raise RuntimeError("TensorRT could not build the yunet fp16 engine.")
        monkeypatch.setattr(faces_trt, "TrtFaces", boom)
        monkeypatch.setattr(faces_trt, "available", lambda: None)
        F.configure("auto", "fp16")
        F.FacePipeline()
        path = F.current_path()
        assert not path.on_gpu and path.fault and "could not build" in path.reason

    def test_an_error_while_running_leaves_the_card_for_good(self, monkeypatch):
        # Another test may have left its own pipeline as the current one; a
        # fault only replaces the current path when it is this runtime's own.
        monkeypatch.setattr(F, "_current", None)
        class Broken:
            calls = 0

            def supports(self, h, w):
                return True

            def detect_raw(self, *a):
                Broken.calls += 1
                raise RuntimeError("out of memory")

            def feature(self, *a):
                raise RuntimeError("out of memory")

        runtime = F.FaceRuntime(Broken(), F.FacePath("gpu", "fp16"))
        detector = F.FaceDetector(runtime=runtime)
        frame = np.zeros((240, 320, 3), np.uint8)
        assert detector.detect(frame) == []          # answered by OpenCV
        assert runtime.trt is None
        assert runtime.path.fault and "failed while finding faces" in runtime.path.reason
        assert F.current_path() is runtime.path
        detector.detect(frame)
        assert Broken.calls == 1                      # not tried again

    def test_a_picture_the_engine_cannot_take_goes_to_opencv_without_a_fault(self):
        class Small:
            def supports(self, h, w):
                return False

            def detect_raw(self, *a):
                raise AssertionError("must not be called")

        runtime = F.FaceRuntime(Small(), F.FacePath("gpu", "fp16"))
        F.FaceDetector(runtime=runtime).detect(np.zeros((240, 320, 3), np.uint8))
        assert runtime.trt is not None and not runtime.path.fault


class TestBackgroundBuild:
    """The first build takes minutes; the server must not wait for it."""

    def test_the_processor_answers_while_the_card_is_built(self, monkeypatch):
        import threading
        from vg.infer import faces_trt

        release = threading.Event()

        class Slow:
            build_seconds = 3.0

            def __init__(self, *a, **k):
                assert release.wait(10)

            def supports(self, h, w):
                return False

        monkeypatch.setattr(faces_trt, "TrtFaces", Slow)
        monkeypatch.setattr(faces_trt, "available", lambda: None)
        F.configure("auto", "fp16", background=True)
        pipeline = F.FacePipeline()                 # returns at once
        path = F.current_path()
        assert not path.on_gpu and not path.fault and "Building" in path.reason
        assert pipeline.observe(np.zeros((240, 320, 3), np.uint8)) == []
        release.set()
        for _ in range(100):
            if F.current_path().on_gpu:
                break
            threading.Event().wait(0.05)
        assert F.current_path().on_gpu
        assert pipeline.detector.runtime.trt is not None

    def test_a_failed_background_build_says_why(self, monkeypatch):
        import threading
        from vg.infer import faces_trt

        def boom(*_a, **_k):
            raise RuntimeError("out of memory")
        monkeypatch.setattr(faces_trt, "TrtFaces", boom)
        monkeypatch.setattr(faces_trt, "available", lambda: None)
        F.configure("auto", "fp16", background=True)
        F.FacePipeline()
        for _ in range(100):
            if "Building" not in F.current_path().reason:
                break
            threading.Event().wait(0.05)
        path = F.current_path()
        assert path.fault and "out of memory" in path.reason


class TestSizeCeiling:
    def test_default_is_1080p_padded(self, monkeypatch):
        from vg.infer import faces_trt
        monkeypatch.delenv("VG_FACE_YUNET_MAX", raising=False)
        assert faces_trt.yunet_max() == (1088, 1920)

    def test_environment_raises_it_and_nonsense_is_ignored(self, monkeypatch):
        from vg.infer import faces_trt
        monkeypatch.setenv("VG_FACE_YUNET_MAX", "3840x2160")
        assert faces_trt.yunet_max() == (2176, 3840)
        monkeypatch.setenv("VG_FACE_YUNET_MAX", "banana")
        assert faces_trt.yunet_max() == (1088, 1920)
        monkeypatch.setenv("VG_FACE_YUNET_MAX", "100x100")
        assert faces_trt.yunet_max() == (1088, 1920)


class TestHealth:
    def test_no_pipeline_no_row(self, bare_live_store):
        F._current = None
        assert "faceEngine" not in [s.key for s in bare_live_store.health().pipeline]

    def test_the_card_reads_as_healthy_information(self, bare_live_store):
        F._current = F.FacePath("gpu", "fp16")
        stage = next(s for s in bare_live_store.health().pipeline if s.key == "faceEngine")
        assert stage.detail == "GPU (TensorRT FP16)" and stage.healthy

    def test_a_fallback_says_why_and_warns(self, bare_live_store):
        F._current = F.FacePath("cpu", reason="Fell back: the graphics card failed.", fault=True)
        health = bare_live_store.health()          # never a 5xx: it is payload
        stage = next(s for s in health.pipeline if s.key == "faceEngine")
        assert not stage.healthy and stage.detail.startswith("Processor. Fell back")

    def test_no_card_on_this_machine_is_not_a_warning(self, bare_live_store):
        F._current = F.FacePath("cpu", reason="The graphics card is not used: no CUDA.")
        stage = next(s for s in bare_live_store.health().pipeline if s.key == "faceEngine")
        assert stage.healthy


# --------------------------------------------------------------------------- the card itself

def _clips() -> list[Path]:
    found = []
    if os.environ.get("VG_FACE_TEST_CLIP"):
        found.append(Path(os.environ["VG_FACE_TEST_CLIP"]))
    found += sorted((REPO / "engine" / "data" / "footage").glob("*.mp4"))
    return [p for p in found if p.is_file()]


def _faces_in(pipeline, clip: Path, want: int = 6):
    cap = cv2.VideoCapture(str(clip))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    out = []
    for index in range(0, max(total, 1), max(1, total // 30)):
        cap.set(cv2.CAP_PROP_POS_FRAMES, index)
        ok, image = cap.read()
        if not ok:
            break
        for face in pipeline.detector.detect(image):
            out.append((image, face))
        if len(out) >= want:
            break
    cap.release()
    return out


@pytest.mark.gpu
@pytest.mark.parametrize("precision", ["fp16", "fp32"])
def test_card_matches_processor(monkeypatch, precision):
    pytest.importorskip("tensorrt")
    torch = pytest.importorskip("torch")
    pytest.importorskip("onnx")
    if not torch.cuda.is_available():
        pytest.skip("no CUDA card")
    clips = _clips()
    if not clips:
        pytest.skip("no recording with a face (set VG_FACE_TEST_CLIP)")

    F.configure("cpu")
    cpu = F.FacePipeline()
    monkeypatch.setenv("VG_FACE_DEVICE", "gpu")
    F.configure("gpu", precision)
    gpu = F.FacePipeline()
    assert F.current_path().on_gpu, F.current_path().reason

    samples = _faces_in(cpu, clips[0])
    if not samples:
        pytest.skip("the recording has no face large enough")

    cosines = []
    for image, face in samples:
        a = cpu.embedder.embed(image, face)
        b = gpu.embedder.embed(image, face)          # same aligned face, other network
        cosines.append(float(a @ b))
        assert a.shape == b.shape == (128,)
    assert min(cosines) >= 0.995, cosines

    for image, _ in samples[:5]:
        found_cpu = cpu.detector.detect(image)
        found_gpu = gpu.detector.detect(image)
        assert len(found_cpu) == len(found_gpu)
        for c, g in zip(found_cpu, found_gpu):
            assert abs(c.confidence - g.confidence) < 0.01
            assert g.raw.shape == c.raw.shape == (15,)
            assert abs(c.x - g.x) <= 10 and abs(c.y - g.y) <= 10
