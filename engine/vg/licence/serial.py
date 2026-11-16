"""The box's serial, read from the hardware.

A licence key works on one box only, so the box needs an identity that does
not travel with a copied disk. On a Jetson that is the board's own serial
number (device tree); on the Windows development PC it is the machine ID.
Nothing else is accepted — not ``/etc/machine-id``, not a network card's MAC —
because a serial the engine made up would be a licence the engine made up.
When none can be read, :func:`read_serial` says why and the box runs as Free.

The raw id is hashed and shown short (``VG-3F7A-91C2``): readable over the
phone, and the board's real serial never leaves the box.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

JETSON_PATHS = (
    Path("/proc/device-tree/serial-number"),
    Path("/sys/firmware/devicetree/base/serial-number"),
)


def short(raw: str) -> str:
    digest = hashlib.sha256(("visionguard:" + raw.strip()).encode("utf-8")).hexdigest()
    hexed = digest[:8].upper()
    return f"VG-{hexed[:4]}-{hexed[4:]}"


def _windows_machine_id() -> tuple[str | None, str | None]:
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography",
                            0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
            value, _ = winreg.QueryValueEx(key, "MachineGuid")
    except OSError as exc:
        return None, f"the Windows machine ID could not be read ({exc})"
    value = str(value or "").strip()
    return (value, None) if value else (None, "the Windows machine ID is empty")


def _device_tree(paths) -> tuple[str | None, str | None]:
    for path in paths:
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            continue
        except OSError as exc:
            return None, f"the board serial could not be read from {path} ({exc})"
        text = data.strip(b"\x00 \t\r\n").decode("ascii", "replace").strip()
        if text:
            return text, None
        return None, f"the board serial at {path} is empty"
    return None, "no board serial was found (this is not a Jetson board or a Windows PC)"


def raw_id(platform: str | None = None, paths=JETSON_PATHS) -> tuple[str | None, str | None]:
    if (platform or sys.platform) == "win32":
        return _windows_machine_id()
    return _device_tree(paths)


def read_serial(platform: str | None = None, paths=JETSON_PATHS) -> tuple[str | None, str | None]:
    """``("VG-XXXX-XXXX", None)`` or ``(None, "why it could not be read")``. Never raises."""
    try:
        raw, why = raw_id(platform, paths)
    except Exception as exc:  # a serial reader must never stop the engine starting
        return None, f"the hardware serial could not be read ({exc})"
    return (short(raw), None) if raw else (None, why)
