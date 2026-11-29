"""P0-FR-005 (spec 034): System Health says where the engine runs."""

import pytest

from vg.developer import machine


@pytest.fixture(autouse=True)
def _fresh_detector(monkeypatch):
    """The answer is read once; each test starts unread and restores after."""
    monkeypatch.setattr(machine, "_engine_host", machine._UNSET)


def test_jetson_when_the_tegra_file_exists(monkeypatch, tmp_path):
    tegra = tmp_path / "nv_tegra_release"
    tegra.write_text("# R36 (release)\n")
    monkeypatch.setattr(machine, "TEGRA_RELEASE", tegra)
    assert machine.engine_host() == "jetson"


def test_pc_when_it_does_not(monkeypatch, tmp_path):
    monkeypatch.setattr(machine, "TEGRA_RELEASE", tmp_path / "missing")
    assert machine.engine_host() == "pc"


def test_the_answer_is_read_once(monkeypatch, tmp_path):
    monkeypatch.setattr(machine, "TEGRA_RELEASE", tmp_path / "missing")
    assert machine.engine_host() == "pc"
    tegra = tmp_path / "later"
    tegra.write_text("x")
    monkeypatch.setattr(machine, "TEGRA_RELEASE", tegra)
    assert machine.engine_host() == "pc"


def test_detection_that_raises_is_none(monkeypatch):
    class Broken:
        def is_file(self):
            raise OSError("cannot look")

    monkeypatch.setattr(machine, "TEGRA_RELEASE", Broken())
    assert machine.engine_host() is None


def test_health_carries_engine_host_camel_case(authed, monkeypatch, tmp_path):
    from vg.api.app import create_app

    monkeypatch.setattr(machine, "TEGRA_RELEASE", tmp_path / "missing")
    body = authed(create_app()).get("/system/health").json()
    assert body["engineHost"] == "pc"


def test_health_stays_200_when_detection_raises(authed, monkeypatch):
    from vg.api.app import create_app

    class Broken:
        def is_file(self):
            raise OSError("cannot look")

    monkeypatch.setattr(machine, "TEGRA_RELEASE", Broken())
    response = authed(create_app()).get("/system/health")
    assert response.status_code == 200
    assert response.json()["engineHost"] is None


def test_live_store_reports_the_same_answer(bare_live_store, monkeypatch, tmp_path):
    tegra = tmp_path / "nv_tegra_release"
    tegra.write_text("x")
    monkeypatch.setattr(machine, "TEGRA_RELEASE", tegra)
    assert bare_live_store.health().engine_host == "jetson"
