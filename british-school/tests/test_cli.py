"""T040 — CLI subcommands exit with the contract-defined codes.

Each test spawns `python src/cli/tracking_query.py ...` in a subprocess so
the full argparse + dispatch path is exercised. Exit codes follow
`specs/004-multicam-person-tracking/contracts/cli-contract.md`:

    0   success
    1   no sightings above threshold
    2   input validation error
   10   access denied
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


_REPO_ROOT = Path(__file__).resolve().parents[1]
_CLI = _REPO_ROOT / "src" / "cli" / "tracking_query.py"


def _run(args: list[str], env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(_CLI), *args],
        capture_output=True, text=True, env=env, cwd=str(_REPO_ROOT),
    )


def test_list_persons_returns_zero_and_valid_json():
    r = _run(["list-persons"])
    assert r.returncode == 0, f"stderr: {r.stderr}"
    payload = json.loads(r.stdout.strip())
    assert "persons" in payload
    assert isinstance(payload["persons"], list)


def test_query_with_invalid_person_id_returns_validation_error():
    r = _run([
        "query",
        "--person-id", "nope-does-not-exist",
        "--cameras", "rtsp://0.0.0.0:554/x",
        "--start", "2026-04-20 08:00:00",
        "--end",   "2026-04-20 09:00:00",
        "--operator", "op1",
    ])
    assert r.returncode == 2, (
        f"expected 2 (input validation), got {r.returncode}\n"
        f"stdout: {r.stdout}\nstderr: {r.stderr}"
    )


def test_realtime_without_person_id_returns_argparse_error():
    """argparse flags its own missing-required errors with exit code 2."""
    r = _run(["realtime", "--cameras", "0", "--operator", "op1"])
    assert r.returncode == 2, (
        f"expected 2, got {r.returncode}\nstderr: {r.stderr}"
    )


def test_query_with_end_before_start_returns_validation_error():
    r = _run([
        "query",
        "--person-id", "any",
        "--cameras", "rtsp://0.0.0.0:554/x",
        "--start", "2026-04-20 10:00:00",
        "--end",   "2026-04-20 09:00:00",
        "--operator", "op1",
    ])
    assert r.returncode == 2
    assert "--end" in r.stderr or "greater than" in r.stderr


def test_query_with_bad_camera_token_returns_validation_error():
    r = _run([
        "query",
        "--person-id", "any",
        "--cameras", "not-a-rtsp-url-nor-int",
        "--start", "2026-04-20 08:00:00",
        "--end",   "2026-04-20 09:00:00",
        "--operator", "op1",
    ])
    assert r.returncode == 2


def test_validate_camera_invalid_token_returns_input_error():
    r = _run(["validate-camera", "--source", "not-a-source"])
    assert r.returncode == 2


def test_validate_camera_bad_rtsp_returns_camera_unreachable():
    r = _run(["validate-camera", "--source", "rtsp://0.0.0.0:554/invalid", "--name", "Bad"])
    # Either an input error (if cv2 refuses outright) or the unreachable exit.
    assert r.returncode in (4, 2), (
        f"expected 4 or 2, got {r.returncode}\nstderr: {r.stderr}"
    )


def test_list_cameras_returns_zero_and_cameras_key():
    r = _run(["list-cameras"])
    assert r.returncode == 0, f"stderr: {r.stderr}"
    payload = json.loads(r.stdout.strip())
    assert "cameras" in payload
    assert isinstance(payload["cameras"], list)
