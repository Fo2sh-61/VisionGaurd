"""Box-level actions (spec 032, research R8): restart, reboot, install,
roll back, restore.

An engine cannot stop and replace itself and then check the result, so each
of these is handed to `tools/vg-helper.sh`, started with

    sudo -n systemd-run --unit=vg-helper-<n> --collect tools/vg-helper.sh <action> ...

which runs it outside the engine's own process tree: it keeps going while the
engine is stopped, and writes `engine/data/developer/helper-result.json` when
done. A machine with no systemd or no password-free sudo (the Windows dev PC,
or a box whose sudo rule was removed) cannot do any of this, and says so
instead of pretending (constitution III).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from vg import config as vgconfig

HELPER = vgconfig.REPO_DIR / "tools" / "vg-helper.sh"
DATA = vgconfig.ENGINE_DIR / "data" / "developer"
RESULT = DATA / "helper-result.json"

_check_lock = threading.Lock()
_checked: tuple[float, "Ability"] | None = None


@dataclass(frozen=True)
class Ability:
    ok: bool
    reason: str | None


def can_run(now: float | None = None) -> Ability:
    """Can this machine run the helper? Cached for a minute (it runs sudo)."""
    global _checked
    now = time.monotonic() if now is None else now
    with _check_lock:
        if _checked is not None and now - _checked[0] < 60:
            return _checked[1]
        ability = _probe()
        _checked = (now, ability)
        return ability


def _probe() -> Ability:
    if not sys.platform.startswith("linux"):
        return Ability(False, "Not on this machine: it is not a Linux box with a systemd service")
    if shutil.which("systemctl") is None or shutil.which("systemd-run") is None:
        return Ability(False, "Not on this machine: systemd is not available")
    if not HELPER.is_file():
        return Ability(False, f"Not on this machine: {HELPER.name} is missing from this install")
    try:
        done = subprocess.run(["sudo", "-n", "true"], capture_output=True, timeout=5)
    except (OSError, subprocess.SubprocessError) as exc:
        return Ability(False, f"Not on this machine: sudo cannot be run ({exc})")
    if done.returncode != 0:
        return Ability(False, "Not on this machine: the password-free sudo rule for the "
                              "service user is missing (see deploy notes)")
    return Ability(True, None)


def forget_ability() -> None:
    global _checked
    with _check_lock:
        _checked = None


class CannotRun(RuntimeError):
    """409 with this sentence."""


def start_helper(action: str, *args: str, runner=subprocess.Popen) -> str:
    """Start the helper outside the engine. Returns the systemd unit name."""
    ability = can_run()
    if not ability.ok:
        raise CannotRun(ability.reason or "Not on this machine")
    unit = f"vg-helper-{action}-{int(time.time())}"
    command = ["sudo", "-n", "systemd-run", f"--unit={unit}", "--collect",
               f"--setenv=VG_REPO={vgconfig.REPO_DIR}", "/bin/bash", str(HELPER), action, *args]
    DATA.mkdir(parents=True, exist_ok=True)
    _write_result({"action": action, "outcome": "running", "detail": "started",
                   "started": _iso(), "finished": None, "running": installed_commit()})
    runner(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
           stderr=subprocess.DEVNULL, start_new_session=True)
    return unit


def last_result() -> dict[str, Any] | None:
    try:
        return json.loads(RESULT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _write_result(value: dict[str, Any]) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = RESULT.with_suffix(".tmp")
    tmp.write_text(json.dumps(value), encoding="utf-8")
    tmp.replace(RESULT)


def _iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def installed_commit(root: Path | None = None) -> str | None:
    path = (root or vgconfig.REPO_DIR) / "INSTALLED_COMMIT"
    try:
        return path.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None
