"""Data & accounts and Site setup helpers (spec 032): the `.env` writer for
the email sender, one-time passwords, backup, and clearing test data.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from vg import config as vgconfig

ENV_FILE = vgconfig.ENGINE_DIR / ".env"
_GMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def set_env(values: dict[str, str], path: Path | None = None) -> None:
    """Set these keys in `engine/.env` and in this process's environment.

    Byte-safe: every other line, comment and line ending is kept exactly as
    it was. A key already present (or commented out as `# KEY`) is replaced
    in place; a new key is added at the end. Nothing is ever written in
    clear anywhere else, and nothing reads the value back to a caller.
    """
    path = path or ENV_FILE
    raw = path.read_bytes() if path.exists() else b""
    eol = b"\r\n" if b"\r\n" in raw else b"\n"
    lines = raw.split(eol) if raw else []
    trailing = bool(raw) and raw.endswith(eol)
    if trailing:
        lines = lines[:-1]
    done = set()
    for i, line in enumerate(lines):
        text = line.decode("utf-8", errors="replace").strip()
        for key, value in values.items():
            if re.match(rf"^#?\s*{re.escape(key)}\s*=", text) or text == f"# {key}" or text == f"#{key}":
                if key in done:
                    continue
                lines[i] = f"{key}={value}".encode("utf-8")
                done.add(key)
    for key, value in values.items():
        if key not in done:
            lines.append(f"{key}={value}".encode("utf-8"))
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(eol.join(lines) + eol)
    os.replace(tmp, path)
    for key, value in values.items():
        os.environ[key] = value


# ------------------------------------------------------------------- backup

#: What a backup holds, relative to engine/. Faces live in the database; the
#: site key keeps every paired phone paired; .env holds the email sender and
#: the phones' notification keys; engine.yaml holds this box's relay address.
BACKUP_FILES = ("data/remote/site_key.pem", ".env", "engine.yaml")
DATABASE = "data/visionguard.db"


def make_backup(serial: str | None, version: str | None, engine_dir: Path | None = None,
                database: Path | None = None) -> bytes:
    """One zip: a consistent copy of the database, the site key, .env and
    engine.yaml, plus manifest.json. Never clips or footage."""
    import io
    import json
    import sqlite3
    import tempfile
    import zipfile
    from datetime import datetime, timezone

    # Files under `data/` follow VG_DATA_DIR when the caller names no folder.
    moved = engine_dir is None
    engine_dir = engine_dir or vgconfig.ENGINE_DIR
    database = database or (vgconfig.database_path() if moved else engine_dir / DATABASE)
    out = io.BytesIO()
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "visionguard.db"
        source = sqlite3.connect(f"file:{database.as_posix()}?mode=ro", uri=True)
        target = sqlite3.connect(copy)
        try:
            source.backup(target)        # consistent even while the engine writes
        finally:
            target.close()
            source.close()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(copy, DATABASE)
            included = [DATABASE]
            for rel in BACKUP_FILES:
                path = (vgconfig.data_dir() / rel[len("data/"):]
                        if moved and rel.startswith("data/") else engine_dir / rel)
                if path.is_file():
                    zf.write(path, rel)
                    included.append(rel)
            zf.writestr("manifest.json", json.dumps({
                "kind": "visionguard-backup", "v": 1, "serial": serial, "version": version,
                "made": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "files": included}, indent=2))
    return out.getvalue()


class BadBackup(ValueError):
    """A plain reason the backup cannot be restored on this box."""


def stage_backup(path: Path, serial: str | None, staging: Path) -> list[str]:
    """Check an uploaded backup and unpack it into `staging` for the helper.
    Returns the files it will replace. Raises `BadBackup`; writes nothing then."""
    import json
    import shutil
    import zipfile

    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise BadBackup("that file is not a VisionGuard backup (not a zip)") from None
    with zf:
        try:
            manifest = json.loads(zf.read("manifest.json"))
        except (KeyError, ValueError):
            raise BadBackup("that file is not a VisionGuard backup (no manifest)") from None
        if manifest.get("kind") != "visionguard-backup":
            raise BadBackup("that file is not a VisionGuard backup")
        if serial is None or manifest.get("serial") != serial:
            raise BadBackup(f"that backup was made on box {manifest.get('serial')}; "
                            f"this box is {serial}")
        if zf.testzip() is not None:
            raise BadBackup("that backup is damaged")
        allowed = {DATABASE, *BACKUP_FILES}
        names = [n for n in zf.namelist() if n != "manifest.json"]
        odd = [n for n in names if n not in allowed]
        if odd or DATABASE not in names:
            raise BadBackup("that backup holds files a backup never has")
        if staging.exists():
            shutil.rmtree(staging)
        for name in names:
            target = staging / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(zf.read(name))
    return names


# ------------------------------------------------------------ test data

#: Rows that are events, clips and attendance: what a box collects while it is
#: tried out. Weapon alerts are NOT here and never will be (constitution rule 10).
CLEAR_TABLES = (
    "sighting", "appearance_sighting", "anchor", "area_count", "hours_snapshot",
    "zone_scene", "fall_scene", "station_event", "station_segment",
    "vehicle_pass", "vehicle_gone", "vehicle_alert_ack", "attention_ack",
    "alert_delivery", "excusal",
)
NEVER_CLEARED = ("weapon_scene",)


def clear_test_data(database: Path, data_dir: Path) -> dict[str, int]:
    """Delete event, clip and attendance rows, and any picture or clip file
    one of them points to under `data_dir`. Returns rows removed per table."""
    import sqlite3

    removed: dict[str, int] = {}
    files: set[Path] = set()
    root = data_dir.resolve()
    conn = sqlite3.connect(database, timeout=30)
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for table in CLEAR_TABLES:
            if table not in tables or table in NEVER_CLEARED:
                continue
            columns = [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')
                       if (r[2] or "").upper() in ("TEXT", "")]
            for row in conn.execute(f'SELECT {", ".join(columns) or "NULL"} FROM "{table}"'):
                for value in row:
                    if isinstance(value, str) and value.lower().endswith(
                            (".mp4", ".jpg", ".jpeg", ".png", ".webm", ".avi")):
                        path = Path(value)
                        path = path if path.is_absolute() else root / value
                        try:
                            if root in path.resolve().parents:
                                files.add(path)
                        except OSError:
                            continue
            removed[table] = conn.execute(f'DELETE FROM "{table}"').rowcount
        # A file a weapon alert points to stays, whoever else points to it.
        for table in NEVER_CLEARED:
            if table not in tables:
                continue
            for row in conn.execute(f'SELECT * FROM "{table}"'):
                for value in row:
                    if isinstance(value, str):
                        path = Path(value)
                        files.discard(path if path.is_absolute() else root / value)
        conn.commit()
    finally:
        conn.close()
    deleted = 0
    for path in files:
        try:
            path.unlink()
            deleted += 1
        except OSError:
            continue
    removed["files"] = deleted
    return removed


def email_sender() -> dict:
    """The sender's address and whether a password is set. Never the password."""
    address = os.environ.get("GMAIL_USER", "").strip() or None
    has_password = bool(os.environ.get("GMAIL_APP_PASSWORD", "").strip())
    return {"address": address, "set": bool(address and has_password)}


def check_gmail(address: str, password: str | None) -> str | None:
    """A plain reason the sender cannot be saved, or None."""
    if not _GMAIL.match(address or ""):
        return "That is not an email address."
    if password is not None:
        flat = password.replace(" ", "")
        if len(flat) != 16 or not flat.isalpha():
            return "A Google app password is 16 letters (spaces are fine)."
    return None
