"""The developer console as an app: its own window, no terminal. Owner's PC only.

    pythonw engine/tools/dev_console_window.py     # what the desktop icon runs

Starts `dev_console.py`'s server inside this process, opens it in a window of its
own (Edge or Chrome with a profile of its own), and ends when that window is
closed. The page is built again first when its source is newer than the build, so
the window never shows an older version. Opening it twice brings a second window
to the same server. What goes wrong is said in a message box; details are in
`~/.visionguard/developer-app.log`.
"""

from __future__ import annotations

import ctypes
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

REPO = TOOLS.parents[1]
WEB = REPO / "web"
PAGE = WEB / "dist-dev" / "dev-console.html"
HOME = Path(os.environ.get("USERPROFILE") or Path.home()) / ".visionguard"
PROFILE = HOME / "developer-window"
ADDRESS = HOME / "developer-app.url"
LOG = HOME / "developer-app.log"
PORT = 8765
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
ALREADY_EXISTS = 183


def stale(page: Path = PAGE, web: Path = WEB) -> bool:
    """Is the built page missing, or older than anything it is built from?"""
    if not page.is_file():
        return True
    built = page.stat().st_mtime
    sources = [p for p in (web / "src").rglob("*") if p.is_file()] + [web / "dev-console.html"]
    return any(p.is_file() and p.stat().st_mtime > built for p in sources)


def build() -> None:
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if npm is None:
        raise RuntimeError("The page has to be built and npm was not found.")
    done = subprocess.run([npm, "run", "build:dev-console"], cwd=WEB, creationflags=NO_WINDOW,
                          capture_output=True, text=True, errors="replace")
    if done.returncode:
        print(done.stdout, done.stderr)
        raise RuntimeError("The page did not build.")


def free_port(wanted: int = PORT) -> int:
    """`wanted`, or any free port when something else already has it."""
    for port in (wanted, 0):
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", port))
                return probe.getsockname()[1]
            except OSError:
                continue
    raise RuntimeError("No free port on this PC.")


def browser() -> str | None:
    for base in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        for tail in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
            found = Path(os.environ.get(base) or "C:/") / tail
            if found.is_file():
                return str(found)
    return None


def window(url: str) -> subprocess.Popen:
    program = browser()
    if program is None:
        raise RuntimeError("Edge or Chrome is needed to show the window, and neither was found.")
    # `?v=` is a new address each time: a page the browser kept from before cannot answer it.
    return subprocess.Popen([
        program, f"--app={url}?v={int(time.time())}", f"--user-data-dir={PROFILE}",
        "--no-first-run", "--no-default-browser-check", "--disable-background-mode",
        "--disable-sync", "--window-size=1240,900"])


def run() -> None:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    lock = kernel.CreateMutexW(None, False, "VisionGuardDeveloperApp")
    if ctypes.get_last_error() == ALREADY_EXISTS:
        for _ in range(60):                      # the first one may still be starting
            if ADDRESS.is_file():
                window(ADDRESS.read_text(encoding="utf-8").strip())
                return
            time.sleep(0.5)
        raise RuntimeError("It is already starting, but its window did not open.")
    try:
        ADDRESS.unlink(missing_ok=True)
        if stale():
            build()
        import uvicorn

        import dev_console

        port = free_port()
        server = uvicorn.Server(uvicorn.Config(
            dev_console.create_app(), host="127.0.0.1", port=port, log_level="warning"))
        threading.Thread(target=server.run, name="developer-console", daemon=True).start()
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.1)
        else:
            raise RuntimeError("The console did not start.")
        url = f"http://127.0.0.1:{port}/"
        shown = window(url)
        ADDRESS.write_text(url, encoding="utf-8")
        shown.wait()                             # until its last window is closed
        server.should_exit = True
    finally:
        ADDRESS.unlink(missing_ok=True)
        kernel.CloseHandle(lock)


def main() -> int:
    HOME.mkdir(exist_ok=True)
    # pythonw has no output of its own, and a library that prints would fail.
    with LOG.open("w", encoding="utf-8", buffering=1) as log:
        sys.stdout = sys.stderr = log
        try:
            run()
            return 0
        except Exception as problem:  # noqa: BLE001 - there is no terminal to show it in
            traceback.print_exc()
            ctypes.windll.user32.MessageBoxW(
                None, f"{problem}\n\nDetails: {LOG}", "VisionGuard Developer", 0x10)
            return 1


if __name__ == "__main__":
    raise SystemExit(main())
