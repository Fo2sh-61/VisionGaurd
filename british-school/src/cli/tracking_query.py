"""
tracking_query.py — CLI entry point for Constrained Multi-Camera Person Tracking.

Subcommands (per `specs/004-multicam-person-tracking/contracts/cli-contract.md`):

  realtime          Live multi-camera tracking session
  query             Historical footage search
  enroll            Register a new EnrolledPerson (Admin only)
  list-persons      Print enrolled profiles
  list-cameras      Print pre-configured cameras + reachability
  validate-camera   Pre-flight validate a single source

Exit codes:
  0   success
  1   completed, no sightings above threshold
  2   input validation error
  3   busy — another session/query is running
  4   camera source unreachable
  5   historical mode processing timeout
  10  access denied

Progress text is written to stderr; the final JSON summary (when
applicable) is written to stdout on a single line so shell callers can
pipe it to `jq`.
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml


# --------------------------------------------------------------- paths / imports

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SRC = _REPO_ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from tracking.audit_logger import AuditLogger  # noqa: E402
from tracking.camera_source import CameraSource  # noqa: E402
from tracking.enroll_db import (  # noqa: E402
    DEFAULT_DB_PATH,
    enroll_person,
    get_profile,
    load_profiles,
)
from tracking.historical_query import HistoricalQuery, QueryBusyError  # noqa: E402
from tracking.realtime_session import RealtimeSession, SessionBusyError  # noqa: E402
from tracking.roles import AccessDeniedError, require_admin, require_operator  # noqa: E402


_CAMERAS_YAML = _REPO_ROOT / "config" / "cameras.yaml"
_USERS_YAML = _REPO_ROOT / "config" / "users.yaml"
_CONFIG_PATH = _REPO_ROOT / "config" / "tracking_config.yaml"


# -------------------------------------------------------------- exit codes

EXIT_OK = 0
EXIT_NO_SIGHTINGS = 1
EXIT_INPUT_VALIDATION = 2
EXIT_BUSY = 3
EXIT_CAMERA_UNREACHABLE = 4
EXIT_TIMEOUT = 5
EXIT_ACCESS_DENIED = 10


# ---------------------------------------------------------------- helpers


def _eprint(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def _print_json(payload: dict) -> None:
    print(json.dumps(payload, default=str), flush=True)


def _load_camera_registry(path: Path = _CAMERAS_YAML) -> dict[str, CameraSource]:
    """Load `config/cameras.yaml` → dict keyed by `camera_id`. Empty if missing."""
    if not path.exists():
        return {}
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    out: dict[str, CameraSource] = {}
    for entry in data.get("cameras", []) or []:
        try:
            cam = CameraSource(
                source_type=entry["source_type"],
                source_value=entry["source_value"],
                display_name=entry["display_name"],
                camera_id=entry.get("camera_id") or str(uuid.uuid4()),
                location_label=entry.get("location_label"),
                is_preconfigured=True,
            )
        except (KeyError, ValueError):
            continue
        out[cam.camera_id] = cam
    return out


def _resolve_camera_token(
    token: str,
    registry: dict[str, CameraSource],
    display_name_hint: str | None = None,
) -> CameraSource:
    """
    Resolve one --cameras token to a CameraSource.

    Precedence:
      1. pre-configured `camera_id` in registry
      2. integer → webcam index
      3. `rtsp://...` → ip_camera
      4. other file path → treated as local clip via `ip_camera` is NOT allowed;
         caller must pass clips via the historical-mode `--clip` override.
    """
    token = token.strip()
    if not token:
        raise ValueError("empty camera token")

    if token in registry:
        return registry[token]

    if token.startswith("rtsp://"):
        return CameraSource(
            source_type="ip_camera",
            source_value=token,
            display_name=display_name_hint or token,
        )

    try:
        idx = int(token)
    except ValueError:
        raise ValueError(
            f"camera token {token!r} is not a camera_id, an int webcam "
            f"index, or an rtsp:// URL"
        )
    return CameraSource(
        source_type="webcam",
        source_value=idx,
        display_name=display_name_hint or f"Webcam {idx}",
    )


def _resolve_cameras(
    tokens: list[str],
    names: list[str] | None,
    registry: dict[str, CameraSource],
) -> list[CameraSource]:
    if names is not None and len(names) != len(tokens):
        raise ValueError(
            f"--names has {len(names)} entries but --cameras has {len(tokens)}"
        )
    out: list[CameraSource] = []
    for i, tok in enumerate(tokens):
        hint = names[i] if names else None
        out.append(_resolve_camera_token(tok, registry, hint))
    return out


def _parse_camera_tokens(arg: str) -> list[str]:
    return [t for t in (arg.split(",") if arg else []) if t.strip()]


def _parse_dt(s: str) -> datetime:
    """Parse 'YYYY-MM-DD HH:MM:SS' (tolerates a 'T' separator)."""
    if "T" in s and " " not in s:
        s = s.replace("T", " ")
    return datetime.strptime(s, "%Y-%m-%d %H:%M:%S")


# --------------------------------------------------------------- argparse


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="tracking_query",
        description="Constrained Multi-Camera Person Tracking CLI",
    )
    sub = p.add_subparsers(dest="command", required=True)

    # --- realtime ---
    rt = sub.add_parser("realtime", help="Start a live multi-camera tracking session")
    rt.add_argument("--person-id", required=True)
    rt.add_argument("--cameras", required=True,
                    help="comma-separated list of camera_id, webcam index, or rtsp:// URL")
    rt.add_argument("--names", default=None,
                    help="comma-separated display names aligned to --cameras (for runtime-entered)")
    rt.add_argument("--timeout", type=int, default=None, help="minutes")
    rt.add_argument("--operator", required=True)
    rt.add_argument("--no-window", action="store_true",
                    help="suppress the cv2 display window (useful for tests / headless)")

    # --- query (historical) ---
    q = sub.add_parser("query", help="Historical footage search")
    q.add_argument("--person-id", required=True)
    q.add_argument("--cameras", required=True)
    q.add_argument("--names", default=None)
    q.add_argument("--start", required=True, help='"YYYY-MM-DD HH:MM:SS"')
    q.add_argument("--end", required=True, help='"YYYY-MM-DD HH:MM:SS"')
    q.add_argument("--output", default=None, help="override PDF output path")
    q.add_argument("--operator", required=True)
    q.add_argument(
        "--clip", action="append", default=[],
        help="per-camera local clip override: <camera_id>=<path>. "
             "Use when the historical source is an exported clip rather than "
             "an RTSP time-seek URL. Repeat for multiple cameras.",
    )

    # --- enroll ---
    en = sub.add_parser("enroll", help="Register an enrolled person (Admin only)")
    en.add_argument("--name", required=True)
    en.add_argument("--role", required=True)
    en.add_argument("--department", required=True)
    en.add_argument("--staff-id", required=True)
    en.add_argument("--face-images", nargs="+", default=[])
    en.add_argument("--body-images", nargs="+", default=[])
    en.add_argument("--operator", required=True)

    # --- list-persons ---
    sub.add_parser("list-persons", help="Print enrolled profiles as JSON")

    # --- list-cameras ---
    sub.add_parser("list-cameras", help="Print pre-configured cameras + reachability")

    # --- validate-camera ---
    vc = sub.add_parser("validate-camera", help="Pre-flight check a single source")
    vc.add_argument("--source", required=True)
    vc.add_argument("--name", default=None)

    return p


# --------------------------------------------------------------- handlers


def _cmd_list_persons(_args) -> int:
    profiles = load_profiles()
    out = [
        {
            "profile_id":       p.profile_id,
            "name":             p.name,
            "role":             p.role,
            "department":       p.department,
            "staff_student_id": p.staff_student_id,
            "face_count":       len(p.face_embeddings),
            "body_count":       len(p.body_embeddings),
        }
        for p in profiles
    ]
    _print_json({"persons": out})
    return EXIT_OK


def _cmd_list_cameras(_args) -> int:
    registry = _load_camera_registry()
    out = []
    for cam in registry.values():
        ok, msg = cam.validate()
        out.append({
            "camera_id":     cam.camera_id,
            "display_name":  cam.display_name,
            "source_type":   cam.source_type,
            "source_value":  cam.source_value,
            "reachable":     ok,
            "message":       msg,
        })
    _print_json({"cameras": out})
    return EXIT_OK


def _cmd_validate_camera(args) -> int:
    try:
        cam = _resolve_camera_token(args.source, {}, args.name)
    except ValueError as e:
        _eprint(f"input error: {e}")
        return EXIT_INPUT_VALIDATION
    ok, msg = cam.validate()
    _print_json({
        "source":       args.source,
        "display_name": cam.display_name,
        "source_type":  cam.source_type,
        "reachable":    ok,
        "message":      msg,
    })
    return EXIT_OK if ok else EXIT_CAMERA_UNREACHABLE


def _cmd_enroll(args) -> int:
    try:
        require_admin(args.operator)
    except AccessDeniedError as e:
        _eprint(f"access denied: {e}")
        return EXIT_ACCESS_DENIED
    if not args.face_images and not args.body_images:
        _eprint("input error: at least one of --face-images or --body-images required")
        return EXIT_INPUT_VALIDATION
    try:
        pid = enroll_person(
            name=args.name,
            role=args.role,
            department=args.department,
            staff_id=args.staff_id,
            face_images=args.face_images,
            body_images=args.body_images,
            operator=args.operator,
        )
    except ValueError as e:
        _eprint(f"input error: {e}")
        return EXIT_INPUT_VALIDATION
    _print_json({"profile_id": pid, "name": args.name})
    return EXIT_OK


def _validate_and_load_profile(person_id: str):
    try:
        return get_profile(person_id)
    except (KeyError, FileNotFoundError) as e:
        _eprint(f"input error: {e}")
        return None


def _validate_camera_count(cameras: list[CameraSource]) -> str | None:
    if not cameras:
        return "at least one camera is required"
    cfg_max = 3
    try:
        with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
        cfg_max = int(cfg.get("query", {}).get("max_cameras", 3))
    except Exception:
        pass
    if len(cameras) > cfg_max:
        return f"too many cameras ({len(cameras)} > max {cfg_max})"
    return None


def _cmd_realtime(args) -> int:
    try:
        tokens = _parse_camera_tokens(args.cameras)
        names = _parse_camera_tokens(args.names) if args.names else None
        cameras = _resolve_cameras(tokens, names, _load_camera_registry())
    except ValueError as e:
        _eprint(f"input error: {e}")
        return EXIT_INPUT_VALIDATION

    err = _validate_camera_count(cameras)
    if err:
        _eprint(f"input error: {err}")
        return EXIT_INPUT_VALIDATION

    profile = _validate_and_load_profile(args.person_id)
    if profile is None:
        return EXIT_INPUT_VALIDATION

    # Pre-flight camera reachability
    for cam in cameras:
        ok, msg = cam.validate()
        if not ok:
            _eprint(f"camera unreachable: {cam.display_name}: {msg}")
            return EXIT_CAMERA_UNREACHABLE

    session = RealtimeSession()
    try:
        require_operator(args.operator)
    except AccessDeniedError as e:
        _eprint(f"access denied: {e}")
        return EXIT_ACCESS_DENIED

    try:
        result = session.run(
            cameras=cameras,
            profile=profile,
            operator=args.operator,
            timeout_min=args.timeout,
            show_window=not args.no_window,
        )
    except AccessDeniedError as e:
        _eprint(f"access denied: {e}")
        return EXIT_ACCESS_DENIED
    except SessionBusyError as e:
        _eprint(f"busy: {e}")
        return EXIT_BUSY

    confirmed = [s for s in result.sightings if not s.is_uncertain]
    uncertain = [s for s in result.sightings if s.is_uncertain]
    duration_s = (
        (result.stopped_at - result.started_at).total_seconds()
        if result.stopped_at else None
    )
    _print_json({
        "mode":                 "realtime",
        "session_id":           result.session_id,
        "person_name":          profile.name,
        "cameras": [
            {"id": c.camera_id, "display_name": c.display_name, "type": c.source_type}
            for c in cameras
        ],
        "duration_seconds":     duration_s,
        "confirmed_sightings":  len(confirmed),
        "uncertain_sightings":  len(uncertain),
        "report_path":          str(result.report_path) if result.report_path else None,
    })
    return EXIT_OK if confirmed else EXIT_NO_SIGHTINGS


def _parse_clip_overrides(raw: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for entry in raw or []:
        if "=" not in entry:
            raise ValueError(f"--clip expects camera_id=path, got {entry!r}")
        cam_id, path = entry.split("=", 1)
        out[cam_id.strip()] = path.strip()
    return out


def _cmd_query(args) -> int:
    try:
        start = _parse_dt(args.start)
        end = _parse_dt(args.end)
        if end <= start:
            raise ValueError("--end must be strictly greater than --start")
        tokens = _parse_camera_tokens(args.cameras)
        names = _parse_camera_tokens(args.names) if args.names else None
        cameras = _resolve_cameras(tokens, names, _load_camera_registry())
        clip_overrides = _parse_clip_overrides(args.clip)
    except ValueError as e:
        _eprint(f"input error: {e}")
        return EXIT_INPUT_VALIDATION

    err = _validate_camera_count(cameras)
    if err:
        _eprint(f"input error: {err}")
        return EXIT_INPUT_VALIDATION

    profile = _validate_and_load_profile(args.person_id)
    if profile is None:
        return EXIT_INPUT_VALIDATION

    try:
        require_operator(args.operator)
    except AccessDeniedError as e:
        _eprint(f"access denied: {e}")
        return EXIT_ACCESS_DENIED

    query = HistoricalQuery()

    report_hook: Any = None
    if args.output:
        out_path = Path(args.output)

        def _custom_report_hook(result):
            from tracking.report_generator import ReportGenerator
            out_path.parent.mkdir(parents=True, exist_ok=True)
            return ReportGenerator().generate_report(
                result, profile, result.confirmed, result.uncertain, out_path,
            )

        report_hook = _custom_report_hook

    try:
        result = query.run(
            cameras=cameras,
            profile=profile,
            time_window_start=start,
            time_window_end=end,
            operator=args.operator,
            clip_overrides=clip_overrides or None,
            report_hook=report_hook,
        )
    except AccessDeniedError as e:
        _eprint(f"access denied: {e}")
        return EXIT_ACCESS_DENIED
    except QueryBusyError as e:
        _eprint(f"busy: {e}")
        return EXIT_BUSY
    except ValueError as e:
        _eprint(f"input error: {e}")
        return EXIT_INPUT_VALIDATION

    _print_json({
        "mode":                 "historical",
        "query_id":             result.query_id,
        "person_name":          profile.name,
        "cameras": [
            {"id": c.camera_id, "display_name": c.display_name, "type": c.source_type}
            for c in cameras
        ],
        "time_window_start":    start.isoformat(),
        "time_window_end":      end.isoformat(),
        "confirmed_sightings":  len(result.confirmed),
        "uncertain_sightings":  len(result.uncertain),
        "report_path":          str(result.report_path) if result.report_path else None,
    })
    return EXIT_OK if result.confirmed else EXIT_NO_SIGHTINGS


# --------------------------------------------------------------- entrypoint


_HANDLERS = {
    "realtime":        _cmd_realtime,
    "query":           _cmd_query,
    "enroll":          _cmd_enroll,
    "list-persons":    _cmd_list_persons,
    "list-cameras":    _cmd_list_cameras,
    "validate-camera": _cmd_validate_camera,
}


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    handler = _HANDLERS.get(args.command)
    if handler is None:
        parser.error(f"unknown command: {args.command}")
    return handler(args)


if __name__ == "__main__":
    sys.exit(main())
