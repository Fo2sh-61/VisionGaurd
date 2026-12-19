"""
Role-based access control for tracking CLI.

Two roles per constitution § 13:
  - admin:    may enroll persons, manage config, view audit logs
  - operator: may run real-time sessions and historical queries

Role assignments come from `config/users.yaml` (git-ignored live copy,
template committed as `users.yaml.template`). A user may appear only in
one list. Missing live file → no one authorized → every check fails
(fail-closed).
"""

from __future__ import annotations

from pathlib import Path

import yaml


_REPO_ROOT = Path(__file__).resolve().parents[2]
_USERS_YAML = _REPO_ROOT / "config" / "users.yaml"


class AccessDeniedError(PermissionError):
    """Raised when a user attempts an action their role does not permit."""


def _load_users(path: Path = _USERS_YAML) -> dict:
    if not path.exists():
        return {"admins": [], "operators": []}
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return {
        "admins": list(data.get("admins") or []),
        "operators": list(data.get("operators") or []),
    }


def check_operator(
    username: str, users_path: str | Path = _USERS_YAML,
) -> bool:
    """
    Return True if `username` is an authorized operator (or admin, since
    admin is a superset). Returns False otherwise — caller is responsible
    for raising AccessDeniedError if desired.
    """
    if not username:
        return False
    users = _load_users(Path(users_path))
    return username in users["operators"] or username in users["admins"]


def check_admin(
    username: str, users_path: str | Path = _USERS_YAML,
) -> bool:
    """Return True if `username` is an authorized admin, False otherwise."""
    if not username:
        return False
    users = _load_users(Path(users_path))
    return username in users["admins"]


def require_operator(
    username: str, users_path: str | Path = _USERS_YAML,
) -> None:
    """Raise AccessDeniedError if `username` is not an authorized operator."""
    if not check_operator(username, users_path):
        raise AccessDeniedError(
            f"user '{username}' is not an authorized operator"
        )


def require_admin(
    username: str, users_path: str | Path = _USERS_YAML,
) -> None:
    """Raise AccessDeniedError if `username` is not an authorized admin."""
    if not check_admin(username, users_path):
        raise AccessDeniedError(
            f"user '{username}' is not an authorized admin"
        )
