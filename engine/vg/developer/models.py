"""Models & speed (spec 032, P32-FR-040…044).

What each model is on this box, rebuilding a TensorRT engine, the detection
thresholds, and measuring how many cameras the box can take.

**When things take effect, said plainly.** A rebuilt engine and a new person
or plate threshold are read when a feature starts, so they apply at the next
engine restart, and the panel says so and offers the restart. The face match
threshold lives on the running gallery and applies at once.
"""

from __future__ import annotations

import dataclasses
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from vg import config as vgconfig

#: The design's three thresholds: (id, label, how to read and set it).
TUNING = (
    ("face", "Face match"),
    ("person", "Person"),
    ("plate", "Plate"),
)
NO_ENGINE = {"face": "OpenCV on the processor: SFace has no engine form"}


def shipped(cfg) -> dict[str, float | None]:
    """The values engine.yaml ships with, before any developer tuning."""
    from vg.infer.faces import SFACE_COSINE_THRESHOLD

    person = cfg.models.get("person")
    plate = cfg.models.get("plates")
    return {"face": round(SFACE_COSINE_THRESHOLD, 3),
            "person": person.conf if person else None,
            "plate": plate.conf if plate else None}


def tuned_config(cfg, tuning: dict[str, float] | None):
    """`cfg` with the developer's person and plate thresholds in place."""
    if not tuning:
        return cfg
    models = dict(cfg.models)
    for key, name in (("person", "person"), ("plate", "plates")):
        value = tuning.get(key)
        if name in models and isinstance(value, (int, float)) and 0 < value < 1:
            models[name] = dataclasses.replace(models[name], conf=float(value))
    return dataclasses.replace(cfg, models=models)


def model_rows(cfg) -> list[dict[str, Any]]:
    from vg.infer.shared import engine_path_for

    rows = []
    for name, model in cfg.models.items():
        weights: Path = model.weights
        engine = engine_path_for(weights, model.imgsz)
        exists = weights.is_file()
        if name in NO_ENGINE or weights.suffix not in (".pt",):
            form = NO_ENGINE.get(name, f"{weights.suffix.lstrip('.') or 'file'} on its own runtime")
            path, can = weights, False
            why = "No engine form"
        elif model.accelerate and engine.is_file():
            form = f"TensorRT, {'half' if model.half else 'full'} precision ({'FP16' if model.half else 'FP32'})"
            path, can, why = engine, True, None
        else:
            form = ("PyTorch (.pt), no engine built yet" if model.accelerate
                    else "PyTorch (.pt), engine switched off for accuracy")
            path, can, why = weights, model.accelerate, (None if model.accelerate
                                                         else "Engine switched off in engine.yaml")
        size = path.stat().st_size / 1024 ** 2 if path.is_file() else None
        rows.append({"id": name, "name": name.replace("_", " ").capitalize(), "form": form,
                     "sizeMb": round(size, 1) if size is not None else None,
                     "present": exists, "canRebuild": can and exists, "why": why if not exists
                     or not can else None})
    return rows


# ---------------------------------------------------------------- jobs

class Jobs:
    """One rebuild or measurement at a time. Never blocks a request."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.current: dict[str, Any] | None = None
        self.last: dict[str, Any] | None = None

    def busy(self) -> dict[str, Any] | None:
        with self._lock:
            return dict(self.current) if self.current else None

    def start(self, kind: str, detail: str, work, done) -> None:
        with self._lock:
            if self.current is not None:
                raise RuntimeError(f"{self.current['kind']} ({self.current['detail']}) is already "
                                   f"running, since {time.strftime('%H:%M', time.localtime(self.current['started']))}")
            self.current = {"kind": kind, "detail": detail, "started": time.time()}

        def run() -> None:
            outcome = "done"
            try:
                result = work()
                outcome = result or "done"
            except Exception as exc:  # noqa: BLE001 - said in the panel and the log
                outcome = f"failed: {exc}"
            with self._lock:
                self.last = {**(self.current or {}), "finished": time.time(), "outcome": outcome}
                self.current = None
            try:
                done(outcome)
            except Exception:  # noqa: BLE001
                pass
        threading.Thread(target=run, name=f"developer-{kind}", daemon=True).start()


def rebuild(name: str) -> str:
    """Build one TensorRT engine with the project's own tool. Checks the file."""
    tool = vgconfig.ENGINE_DIR / "tools" / "build_engines.py"
    done = subprocess.run([sys.executable, str(tool), "--force", "--only", name],
                          capture_output=True, text=True, timeout=30 * 60)
    tail = (done.stdout + done.stderr).strip().splitlines()[-3:]
    if done.returncode != 0:
        raise RuntimeError(" / ".join(tail) or f"the build tool stopped with code {done.returncode}")
    return "built; restart the engine to use it"


def measure(workers_load, seconds: float = 600, sample: float = 10.0,
            sleep=time.sleep) -> dict[str, Any]:
    """Sample the workers' own measured busy time for `seconds` and work out
    how many cameras like today's average fit before the graphics chip or the
    processor reaches 85 %. `workers_load()` returns
    {"cameras": int, "gpu_ms_per_s": float, "cpu_ms_per_s": float, "cores": int}."""
    samples = []
    end = time.monotonic() + seconds
    while True:
        reading = workers_load()
        if reading and reading.get("cameras"):
            samples.append(reading)
        if time.monotonic() >= end:
            break
        sleep(sample)
    if not samples:
        raise RuntimeError("no camera was running to measure")
    cameras = sum(s["cameras"] for s in samples) / len(samples)
    gpu = sum(s["gpu_ms_per_s"] for s in samples) / len(samples)
    cpu = sum(s["cpu_ms_per_s"] for s in samples) / len(samples)
    cores = samples[-1].get("cores") or 1
    per_gpu = gpu / cameras if cameras else 0
    per_cpu = cpu / cameras if cameras else 0
    limits = []
    if per_gpu > 0:
        limits.append(0.85 * 1000 / per_gpu)
    if per_cpu > 0:
        limits.append(0.85 * 1000 * cores / per_cpu)
    if not limits:
        raise RuntimeError("the workers reported no busy time to measure")
    limit = int(min(limits))
    return {"limit": limit, "basis": (
        f"{len(samples)} samples over {seconds / 60:.0f} min with {cameras:.1f} cameras at "
        f"today's settings: {per_gpu:.0f} ms of graphics chip and {per_cpu:.0f} ms of processor "
        f"per camera each second; limit at 85 % of the busier one")}
