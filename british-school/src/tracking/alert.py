"""
AlertManager — non-blocking audio beep on confirmed detection.

Platform-aware: `winsound.Beep` on Windows, terminal bell on Linux/Mac.
Always runs the beep in a daemon thread so the main display loop never
blocks. Research D-003 / spec FR-017.
"""

from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

import yaml


_REPO_ROOT = Path(__file__).resolve().parents[2]
_CONFIG_PATH = _REPO_ROOT / "config" / "tracking_config.yaml"


def _load_beep_config(path: Path = _CONFIG_PATH) -> tuple[int, int]:
    """Return (frequency_hz, duration_ms) from tracking_config.yaml."""
    try:
        cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
        rt = cfg.get("realtime", {})
        return int(rt.get("beep_frequency_hz", 1000)), int(rt.get("beep_duration_ms", 150))
    except Exception:
        return 1000, 150


class AlertManager:
    """Emits a short beep on demand, without blocking the caller."""

    def __init__(self, config_path: str | Path = _CONFIG_PATH):
        self.frequency_hz, self.duration_ms = _load_beep_config(Path(config_path))

    def _beep_windows(self) -> None:
        try:
            import winsound  # Windows-only stdlib
            winsound.Beep(self.frequency_hz, self.duration_ms)
        except Exception:
            # Fallback if winsound is unavailable on this Windows install
            sys.stdout.write("\a")
            sys.stdout.flush()

    def _beep_posix(self) -> None:
        # Terminal bell. Non-blocking; trivial I/O.
        try:
            sys.stdout.write("\a")
            sys.stdout.flush()
        except Exception:
            pass

    def beep(self) -> None:
        """
        Fire a beep in a daemon thread. Returns immediately (target < 50ms
        including thread spawn).
        """
        target = self._beep_windows if os.name == "nt" else self._beep_posix
        threading.Thread(target=target, daemon=True, name="alert-beep").start()
