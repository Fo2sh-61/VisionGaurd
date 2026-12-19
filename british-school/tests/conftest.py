"""
pytest configuration — make `src/` importable as a root package and gate
tests on presence of binary fixtures (see tests/fixtures/README.md).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SRC = _REPO_ROOT / "src"
_FIXTURES = _REPO_ROOT / "tests" / "fixtures"

if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))


def _fixture_exists(name: str) -> bool:
    return (_FIXTURES / name).exists()


def require_fixture(name: str) -> Path:
    path = _FIXTURES / name
    if not path.exists():
        pytest.skip(f"fixture missing: {path} (see tests/fixtures/README.md)")
    return path


@pytest.fixture
def fixtures_dir() -> Path:
    return _FIXTURES
