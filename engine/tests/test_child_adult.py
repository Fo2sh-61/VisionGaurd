"""The child/adult reader: its rules without a GPU, and one real check where there is one."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vg.infer import child_adult as ca  # noqa: E402
from vg.infer.child_adult import ChildAdultReader  # noqa: E402

CHECK = Path("E:/StandaloneTests/KidAdultTest/ready_for_vg/check")


def crop(h=60, w=40):
    return np.full((h, w, 3), 120, dtype=np.uint8)


class FakeReader(ChildAdultReader):
    """A reader whose GPU call is replaced: it answers 0.25 and keeps the batch sizes."""

    def __init__(self):
        super().__init__(SimpleNamespace(weights=Path("nowhere.onnx"), version="t"))
        self.batches: list[int] = []
        self._set(True, None)

    def _execute(self, batch):
        self.batches.append(int(batch.shape[0]))
        return np.full(batch.shape[0], 0.25, dtype=np.float32)


def test_small_crops_are_not_read():
    r = FakeReader()
    got = r.chances([crop(23, 40), crop(40, 23), crop(24, 24), None, np.zeros((50, 50), np.uint8)])
    assert got == [None, None, 0.25, None, None]
    assert r.batches == [1]


def test_batches_of_at_most_32_in_order():
    r = FakeReader()
    got = r.chances([crop()] * 70)
    assert r.batches == [32, 32, 6]
    assert len(got) == 70 and all(g == 0.25 for g in got)


def test_unread_crops_keep_their_place():
    r = FakeReader()
    got = r.chances([crop(10, 10), crop(), crop(10, 10), crop()])
    assert got == [None, 0.25, None, 0.25]


def test_not_ready_answers_none_for_everything():
    r = FakeReader()
    r._set(False, "starting")
    assert r.chances([crop(), crop()]) == [None, None]
    assert r.batches == []
    assert r.chances([]) == []


def test_new_reader_says_starting():
    r = ChildAdultReader(SimpleNamespace(weights=Path("nowhere.onnx"), version="t"))
    assert (r.ready, r.reason) == (False, "starting")


def test_missing_model_file_has_a_plain_reason(tmp_path):
    r = ChildAdultReader(SimpleNamespace(weights=tmp_path / "gone.onnx", version="t"))
    r.start()
    assert r.wait(10) is False
    assert r.reason == f"model file missing: {tmp_path / 'gone.onnx'}"


def test_no_tensorrt_has_a_plain_reason(tmp_path, monkeypatch):
    onnx = tmp_path / "m.onnx"
    onnx.write_bytes(b"x")
    monkeypatch.setattr("vg.infer.shared.tensorrt_available", lambda: False)
    r = ChildAdultReader(SimpleNamespace(weights=onnx, version="t"))
    r.start()
    r.wait(10)
    assert r.reason == "needs the GPU (TensorRT is not available on this box)"


def test_a_build_failure_is_reported_not_raised(tmp_path, monkeypatch):
    onnx = tmp_path / "m.onnx"
    onnx.write_bytes(b"x")
    r = ChildAdultReader(SimpleNamespace(weights=onnx, version="t"))
    monkeypatch.setattr(r, "_check_prerequisites", lambda: None)

    def boom():
        raise RuntimeError("out of memory\n on the card")

    monkeypatch.setattr(r, "_load_engine", boom)
    r.start()
    r.wait(10)
    assert r.ready is False
    assert r.reason == "could not build: out of memory on the card"


def test_failures_in_a_row_turn_the_reader_off(monkeypatch):
    r = FakeReader()
    monkeypatch.setattr(r, "_execute", lambda b: (_ for _ in ()).throw(RuntimeError("lost")))
    for _ in range(ca.MAX_FAILURES - 1):
        assert r.chances([crop()]) == [None]
        assert r.ready is True
    assert r.chances([crop()]) == [None]
    assert r.ready is False and r.reason == "stopped while reading: lost"


def test_one_failed_read_does_not_switch_the_reader_off(monkeypatch):
    r = FakeReader()
    good = r._execute
    calls = {"n": 0}

    def flaky(b):
        calls["n"] += 1
        if calls["n"] in (1, 3):
            raise RuntimeError("blip")
        return good(b)

    monkeypatch.setattr(r, "_execute", flaky)
    got = [r.chances([crop()]) for _ in range(5)]
    assert got == [[None], [0.25], [None], [0.25], [0.25]]
    assert r.ready is True


def test_wait_before_start_does_not_raise():
    r = FakeReader()
    r._thread = __import__("threading").Thread(target=lambda: None)
    assert r.wait(0.1) is True


def test_no_cuda_gpu_means_no_reader_and_no_cpu_fallback(tmp_path, monkeypatch):
    import torch
    onnx = tmp_path / "m.onnx"
    onnx.write_bytes(b"x")
    monkeypatch.setattr("vg.infer.shared.tensorrt_available", lambda: True)
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    r = ChildAdultReader(SimpleNamespace(weights=onnx, version="t"))
    r.start()
    r.wait(10)
    assert r.ready is False
    assert r.reason.startswith("needs the GPU")
    assert r.chances([crop(), crop()]) == [None, None]


def test_engine_file_name_carries_version_and_gpu():
    f = ca.engine_file_for(Path("m/child_adult.onnx"), "11.2.1.2", "NVIDIA GeForce RTX 2080 with Max-Q")
    assert f == Path("m/child_adult.trt11.2.1.2.nvidia-geforce-rtx-2080-with-max-q.engine")


def test_preprocess_range_and_shape():
    x = ca.preprocess(crop())
    assert x.shape == (3, 224, 224) and x.dtype == np.float32
    assert -1.0 <= x.min() and x.max() <= 1.0


def test_declared_in_engine_yaml():
    from vg import config as vgconfig

    m = vgconfig.load().models["child_adult"]
    assert m.weights.name == "child_adult.onnx" and m.weights.suffix != ".engine"


def _gpu():
    from vg.infer.shared import tensorrt_available

    return tensorrt_available()


@pytest.mark.skipif(not CHECK.is_dir() or not _gpu(),
                    reason="needs the hand-over check crops and TensorRT on this PC")
def test_real_reader_matches_the_hand_over_check():
    from vg import config as vgconfig

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    from check_child_adult import check

    model = vgconfig.load().models["child_adult"]
    if not model.exists():
        pytest.skip("child_adult.onnx is not on this machine")
    reader = ChildAdultReader(model)
    reader.start()
    assert reader.wait(600), reader.reason
    worst, same, total = check(CHECK, reader)
    assert worst < 0.02
    assert same == total == 12


def test_a_nan_or_inf_answer_is_no_read_never_an_adult(monkeypatch):
    r = FakeReader()
    monkeypatch.setattr(
        r, "_execute",
        lambda b: np.array([np.nan, np.inf, -np.inf, 0.3][:b.shape[0]], dtype=np.float32))
    got = r.chances([crop()] * 4)
    assert got == [None, None, None, pytest.approx(0.3)]
    assert 0.0 not in got


def test_model_notice_and_ignore_rules():
    import subprocess
    root = Path(__file__).resolve().parents[2]
    notice = (root / "models" / "child_adult" / "NOTICE.md").read_text(encoding="utf-8")
    assert "Apache-2.0" in notice and "CC BY 4.0" in notice
    for name in ("x.onnx", "x.engine"):
        done = subprocess.run(["git", "check-ignore", "-q", f"models/child_adult/{name}"],
                              cwd=root)
        assert done.returncode == 0, name


class TestAppStartup:
    """`_start_child_adult` never raises and always says why there is no reader."""

    def test_no_model_entry_gives_a_plain_reason(self):
        from vg.api.app import _start_child_adult
        reader, why = _start_child_adult(SimpleNamespace(models={}))
        assert reader is None and why == "no child/adult model is set up"

    def test_a_reader_that_fails_to_build_gives_a_reason_and_does_not_raise(
            self, monkeypatch):
        from vg.api.app import _start_child_adult

        def boom(self):
            raise RuntimeError("no GPU here")
        monkeypatch.setattr(ChildAdultReader, "start", boom)
        entry = SimpleNamespace(weights=Path("nowhere.onnx"), version="t")
        reader, why = _start_child_adult(SimpleNamespace(models={"child_adult": entry}))
        assert reader is None and "no GPU here" in why

    def test_a_good_entry_gives_a_started_reader(self, monkeypatch):
        from vg.api.app import _start_child_adult
        started = []
        monkeypatch.setattr(ChildAdultReader, "start",
                            lambda self: started.append(self))
        entry = SimpleNamespace(weights=Path("nowhere.onnx"), version="t")
        reader, why = _start_child_adult(SimpleNamespace(models={"child_adult": entry}))
        assert why is None and reader is not None and started == [reader]
