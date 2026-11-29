"""The Machine section (spec 032, P32-FR-020…022): live readings, what is
using the memory, the engine log, and the support bundle.

Every reading is measured on the box or comes back as `{"value": None,
"reason": ...}`. Never a zero standing in for "could not read", which would
look like an idle machine (constitution III).
"""

from __future__ import annotations

import io
import json
import os
import platform
import re
import shutil
import sys
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from vg import config as vgconfig

GB = 1024 ** 3

#: A Jetson board has this file; no other machine does.
TEGRA_RELEASE = Path("/etc/nv_tegra_release")
_UNSET: Any = object()
_engine_host: Any = _UNSET


def engine_host() -> str | None:
    """"jetson" on a Jetson board, "pc" on any other machine, None only when
    this cannot be told. Read once, never raises (System Health stays 200)."""
    global _engine_host
    if _engine_host is _UNSET:
        try:
            _engine_host = "jetson" if TEGRA_RELEASE.is_file() else "pc"
        except Exception:
            _engine_host = None
    return _engine_host

#: Where the engine's own log is, in order of preference. On the Jetson the
#: systemd unit appends stdout/stderr to the second one.
LOG_CANDIDATES = (
    lambda: os.environ.get("VG_LOG_FILE") or None,
    lambda: str(Path.home() / ".local" / "state" / "visionguard" / "engine.log"),
    lambda: str(vgconfig.ENGINE_DIR / "data" / "logs" / "engine.log"),
)

ERROR_WORDS = re.compile(r"ERROR|Traceback|failed|exception|CRITICAL", re.IGNORECASE)

#: In anything copied into the support bundle: secrets in config values and
#: the user:password part of camera addresses.
_SECRET_LINE = re.compile(
    r"^(\s*[\w.-]*(password|passwd|secret|token|api_key|apikey|key)[\w.-]*\s*[:=]\s*).+$",
    re.IGNORECASE | re.MULTILINE)
_URL_CREDENTIALS = re.compile(r"(\w+://)[^/@\s:]+:[^/@\s]+@")


def reading(value: float | None, unit: str, note: str | None = None,
            reason: str | None = None) -> dict[str, Any]:
    if value is None:
        return {"value": None, "unit": unit, "note": None,
                "reason": reason or "not readable on this machine"}
    return {"value": round(float(value), 1), "unit": unit, "note": note, "reason": None}


def _psutil():
    try:
        import psutil
        return psutil
    except Exception:
        return None


# --------------------------------------------------------------------- tiles

def memory() -> dict[str, Any]:
    ps = _psutil()
    if ps is None:
        return reading(None, "GB", reason="psutil is not installed")
    mem = ps.virtual_memory()
    free = mem.available / GB
    note = f"{free:.1f} GB free of {mem.total / GB:.1f} GB"
    if free < 1.0:
        note = f"Tight: {free:.1f} GB free of {mem.total / GB:.1f} GB"
    return {**reading(mem.used / GB, "GB", note), "total": round(mem.total / GB, 1),
            "tight": free < 1.0}


def _jetson_gpu_load() -> float | None:
    """Jetson: the GPU's own load file, per-mille. None when there is none."""
    for path in sorted(Path("/sys/devices/platform").glob("**/gpu*/load"))[:5] + \
            sorted(Path("/sys/devices").glob("gpu.0/load")):
        try:
            return int(path.read_text().strip()) / 10.0
        except (OSError, ValueError):
            continue
    return None


def gpu() -> dict[str, Any]:
    load = None
    if sys.platform.startswith("linux"):
        try:
            load = _jetson_gpu_load()
        except OSError:
            load = None
    if load is None:
        try:
            from vg.api.live import _gpu_percent
            load = _gpu_percent()
        except Exception:
            load = None
    return reading(load, "%", "Busy right now" if load is not None else None,
                   "no graphics-chip reading on this machine (no Jetson load file, no NVIDIA driver)")


def temperature() -> dict[str, Any]:
    hottest = None
    zones = sorted(Path("/sys/class/thermal").glob("thermal_zone*/temp")) \
        if Path("/sys/class/thermal").exists() else []
    for zone in zones:
        try:
            value = int(zone.read_text().strip()) / 1000.0
        except (OSError, ValueError):
            continue
        if 0 < value < 150 and (hottest is None or value > hottest):
            hottest = value
    if hottest is None:
        return reading(None, "°C", reason="this machine does not report its temperature")
    return reading(hottest, "°C", "Hot" if hottest >= 80 else "Normal")


def disk(path: Path | None = None) -> dict[str, Any]:
    target = path or vgconfig.ENGINE_DIR
    try:
        usage = shutil.disk_usage(target)
    except OSError as exc:
        return reading(None, "GB", reason=f"the disk cannot be read ({exc.strerror or exc})")
    return {**reading(usage.used / GB, "GB", f"{usage.free / GB:.0f} GB free"),
            "total": round(usage.total / GB, 1)}


def uptime() -> dict[str, Any]:
    ps = _psutil()
    if ps is None:
        return reading(None, "h", reason="psutil is not installed")
    hours = (time.time() - ps.boot_time()) / 3600
    whole = int(hours)
    return reading(hours, "h", f"Up {whole} h {int((hours - whole) * 60)} min")


def tiles() -> dict[str, Any]:
    return {"memory": memory(), "gpu": gpu(), "temperature": temperature(),
            "disk": disk(), "uptime": uptime()}


# ---------------------------------------------------------- memory breakdown

def breakdown() -> dict[str, Any]:
    """What is using the memory: Ask's model server, the engine and its other
    children, everything else, and what is free. GB, or a reason."""
    ps = _psutil()
    if ps is None:
        return {"ask": None, "engine": None, "system": None, "free": None,
                "total": None, "reason": "psutil is not installed"}
    mem = ps.virtual_memory()
    me = ps.Process()
    ask = engine = 0.0
    try:
        engine += me.memory_info().rss
        for child in me.children(recursive=True):
            try:
                rss = child.memory_info().rss
                if "llama" in (child.name() or "").lower():
                    ask += rss
                else:
                    engine += rss
            except (ps.NoSuchProcess, ps.AccessDenied):
                continue
    except (ps.NoSuchProcess, ps.AccessDenied) as exc:
        return {"ask": None, "engine": None, "system": None, "free": None,
                "total": round(mem.total / GB, 1), "reason": f"process memory not readable ({exc})"}
    used = mem.total - mem.available
    system = max(0.0, used - ask - engine)
    return {"ask": round(ask / GB, 2), "engine": round(engine / GB, 2),
            "system": round(system / GB, 2), "free": round(mem.available / GB, 2),
            "total": round(mem.total / GB, 1), "reason": None}


# ----------------------------------------------------------------------- log

def log_file() -> Path | None:
    for candidate in LOG_CANDIDATES:
        value = candidate()
        if value and Path(value).is_file():
            return Path(value)
    return None


def log_tail(lines: int = 200, errors_only: bool = False) -> dict[str, Any]:
    path = log_file()
    if path is None:
        return {"lines": [], "file": None,
                "reason": "No engine log file on this machine. On a box it is "
                          "~/.local/state/visionguard/engine.log; set VG_LOG_FILE elsewhere."}
    lines = max(1, min(int(lines), 5000))
    tail = _tail(path, lines * (20 if errors_only else 1))
    if errors_only:
        tail = [line for line in tail if ERROR_WORDS.search(line)]
    return {"lines": tail[-lines:], "file": str(path), "reason": None}


def _tail(path: Path, lines: int) -> list[str]:
    """The last `lines` lines, read from the end so a big log costs little."""
    with path.open("rb") as fh:
        fh.seek(0, os.SEEK_END)
        size = fh.tell()
        block, data = 64 * 1024, b""
        while size > 0 and data.count(b"\n") <= lines:
            step = min(block, size)
            size -= step
            fh.seek(size)
            data = fh.read(step) + data
    text = data.decode("utf-8", errors="replace").splitlines()
    return text[-lines:]


# --------------------------------------------------------------- the bundle

def redact(text: str) -> str:
    text = _URL_CREDENTIALS.sub(r"\1***:***@", text)
    return _SECRET_LINE.sub(lambda m: m.group(1) + "***", text)


def versions() -> dict[str, Any]:
    root = vgconfig.REPO_DIR
    found: dict[str, Any] = {"python": sys.version.split()[0], "platform": platform.platform()}
    installed = root / "INSTALLED_COMMIT"
    if installed.is_file():
        found["installed_commit"] = installed.read_text(encoding="utf-8").strip()
    tegra = TEGRA_RELEASE
    if tegra.is_file():
        found["l4t"] = tegra.read_text(encoding="utf-8", errors="replace").splitlines()[0]
    try:
        import tensorrt  # type: ignore
        found["tensorrt"] = tensorrt.__version__
    except Exception:
        found["tensorrt"] = None
    for module in ("torch", "cv2", "numpy", "fastapi", "ultralytics"):
        try:
            found[module] = __import__(module).__version__
        except Exception:
            found[module] = None
    return found


def support_bundle(health: dict[str, Any] | None = None,
                   settings: dict[str, Any] | None = None) -> bytes:
    """One zip: logs, versions, redacted settings, readings. Never `.env`, the
    database, faces or pictures (P32-FR-022)."""
    out = io.BytesIO()
    made = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        path = log_file()
        if path is not None:
            zf.writestr("engine.log", redact("\n".join(_tail(path, 5000))) + "\n")
        ask_log = vgconfig.ENGINE_DIR / "data" / "logs" / "ask-model.log"
        if ask_log.is_file():
            zf.writestr("ask-model.log", redact("\n".join(_tail(ask_log, 2000))) + "\n")
        yaml_file = vgconfig.ENGINE_DIR / "engine.yaml"
        if yaml_file.is_file():
            zf.writestr("engine.yaml", redact(yaml_file.read_text(encoding="utf-8", errors="replace")))
        zf.writestr("versions.json", json.dumps(versions(), indent=2))
        zf.writestr("readings.json", json.dumps(
            {"tiles": tiles(), "memory": breakdown()}, indent=2, default=str))
        if health is not None:
            zf.writestr("health.json", redact(json.dumps(health, indent=2, default=str)))
        if settings is not None:
            zf.writestr("developer-settings.json", json.dumps(settings, indent=2, default=str))
        zf.writestr("README.txt", (
            f"VisionGuard support bundle, made {made}.\n"
            "Logs, versions, readings and settings with secrets removed.\n"
            "It holds no passwords, keys, .env file, database, faces or pictures.\n"))
    return out.getvalue()
