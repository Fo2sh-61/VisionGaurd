"""T014 — tracking_config.yaml structure and required keys."""

from pathlib import Path

import yaml


_REPO_ROOT = Path(__file__).resolve().parents[1]
_CONFIG = _REPO_ROOT / "config" / "tracking_config.yaml"


def test_config_loads_and_has_required_keys():
    cfg = yaml.safe_load(_CONFIG.read_text(encoding="utf-8"))

    assert cfg["thresholds"]["cross_camera_match"] == 0.48
    assert cfg["realtime"]["target_latency_ms"] == 2000
    assert cfg["query"]["max_cameras"] == 3


def test_config_label_thresholds_ordered():
    cfg = yaml.safe_load(_CONFIG.read_text(encoding="utf-8"))
    t = cfg["thresholds"]
    assert t["high_label"] > t["medium_label"] > t["low_label"]
    assert t["low_label"] == t["cross_camera_match"]
