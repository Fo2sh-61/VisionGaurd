"""T039 — role checks + append-only audit log semantics."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest
import yaml

from tracking.audit_logger import AuditLogger
from tracking.roles import (
    AccessDeniedError,
    check_admin,
    check_operator,
    require_admin,
    require_operator,
)


def _users_yaml(tmp: Path, *, admins: list[str], operators: list[str]) -> Path:
    p = tmp / "users.yaml"
    p.write_text(yaml.safe_dump({"admins": admins, "operators": operators}), encoding="utf-8")
    return p


# ------------------------------------------------------------ role predicates


def test_check_operator_true_for_registered_operator():
    with tempfile.TemporaryDirectory() as d:
        users = _users_yaml(Path(d), admins=[], operators=["op1"])
        assert check_operator("op1", users) is True


def test_check_admin_false_for_operator_only_user():
    with tempfile.TemporaryDirectory() as d:
        users = _users_yaml(Path(d), admins=["admin1"], operators=["op1"])
        assert check_admin("op1", users) is False


def test_admin_is_also_operator():
    with tempfile.TemporaryDirectory() as d:
        users = _users_yaml(Path(d), admins=["admin1"], operators=[])
        assert check_operator("admin1", users) is True


def test_require_operator_raises_for_unknown_user():
    with tempfile.TemporaryDirectory() as d:
        users = _users_yaml(Path(d), admins=[], operators=["op1"])
        with pytest.raises(AccessDeniedError):
            require_operator("intruder", users)


def test_require_admin_raises_for_operator_only_user():
    with tempfile.TemporaryDirectory() as d:
        users = _users_yaml(Path(d), admins=["admin1"], operators=["op1"])
        with pytest.raises(AccessDeniedError):
            require_admin("op1", users)


def test_missing_users_yaml_fails_closed():
    with tempfile.TemporaryDirectory() as d:
        # No file created.
        missing = Path(d) / "nope.yaml"
        assert check_operator("anyone", missing) is False
        assert check_admin("anyone", missing) is False


def test_empty_username_rejected():
    with tempfile.TemporaryDirectory() as d:
        users = _users_yaml(Path(d), admins=["admin1"], operators=["op1"])
        assert check_operator("", users) is False
        assert check_admin("", users) is False


# ----------------------------------------------------- audit log append-only


def test_audit_logger_appends_without_modifying_prior_lines():
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "audit.jsonl"
        log = AuditLogger(path)

        log.write({"entry_id": "1", "event": "first"})
        before_lines = path.read_text(encoding="utf-8").splitlines()
        before_snapshot = path.read_bytes()

        log.write({"entry_id": "2", "event": "second"})

        after_lines = path.read_text(encoding="utf-8").splitlines()
        after_bytes = path.read_bytes()

        assert len(after_lines) == len(before_lines) + 1
        # Prior line bytes are unchanged (prefix still identical).
        assert after_bytes.startswith(before_snapshot), (
            "audit log must not rewrite prior lines"
        )
        assert json.loads(after_lines[0])["entry_id"] == "1"
        assert json.loads(after_lines[1])["entry_id"] == "2"


def test_audit_logger_creates_parent_directory():
    with tempfile.TemporaryDirectory() as d:
        nested = Path(d) / "new" / "sub" / "audit.jsonl"
        assert not nested.parent.exists()
        AuditLogger(nested).write({"entry_id": "x"})
        assert nested.exists()
        content = json.loads(nested.read_text(encoding="utf-8").strip())
        assert content["entry_id"] == "x"


def test_audit_logger_handles_non_ascii_and_datetime_via_default_str():
    from datetime import datetime as dt
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "audit.jsonl"
        AuditLogger(path).write({
            "entry_id":   "é",
            "timestamp":  dt(2026, 4, 20, 8, 0, 0),   # must be str-coerced
        })
        line = path.read_text(encoding="utf-8").strip()
        entry = json.loads(line)
        assert entry["entry_id"] == "é"
        assert "2026-04-20" in entry["timestamp"]
