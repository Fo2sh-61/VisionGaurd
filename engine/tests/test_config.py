"""Config loading and schedule evaluation.

The schedule tests matter more than they look: a wrong answer here means either
a silent security hole (zone never fires) or an alert storm (fires all day).

Run:  python -m pytest engine/tests -q
"""

from __future__ import annotations

import sys
from datetime import datetime, time as dtime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vg import config as cfg  # noqa: E402


# --- helpers ---------------------------------------------------------------

def at(day: str, hhmm: str) -> datetime:
    """A datetime on a known weekday. 2026-08-03 is a Monday."""
    monday = 3
    offset = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"].index(day)
    hh, mm = (int(x) for x in hhmm.split(":"))
    return datetime(2026, 8, monday + offset, hh, mm)


# --- schedule --------------------------------------------------------------

class TestScheduleOutside:
    """'outside' = a lab that is off-limits except during its open hours."""

    schedule = cfg.Schedule(
        mode="outside",
        days=("mon", "tue", "wed", "thu", "fri"),
        start=dtime(8, 0),
        end=dtime(16, 0),
    )

    @pytest.mark.parametrize("when", ["06:12", "07:59", "16:00", "23:30", "00:01"])
    def test_restricted_out_of_hours(self, when):
        assert self.schedule.is_restricted_at(at("wed", when)) is True

    @pytest.mark.parametrize("when", ["08:00", "12:00", "15:59"])
    def test_open_during_hours(self, when):
        assert self.schedule.is_restricted_at(at("wed", when)) is False

    def test_weekend_is_restricted_all_day(self):
        # The lab is only open on weekdays, so Saturday noon is still a breach.
        assert self.schedule.is_restricted_at(at("sat", "12:00")) is True
        assert self.schedule.is_restricted_at(at("sun", "12:00")) is True


class TestScheduleInside:
    """'inside' = an exam hall, off-limits only while a session is running."""

    schedule = cfg.Schedule(
        mode="inside",
        days=("mon", "tue", "wed", "thu", "fri"),
        start=dtime(9, 0),
        end=dtime(11, 0),
    )

    def test_restricted_during_window(self):
        assert self.schedule.is_restricted_at(at("tue", "10:00")) is True

    def test_free_outside_window(self):
        assert self.schedule.is_restricted_at(at("tue", "08:59")) is False
        assert self.schedule.is_restricted_at(at("tue", "11:00")) is False

    def test_free_on_unscheduled_day(self):
        # No exam on Saturday, so nothing is restricted.
        assert self.schedule.is_restricted_at(at("sat", "10:00")) is False


class TestScheduleAlways:
    def test_always_restricted(self):
        schedule = cfg.Schedule(mode="always")
        assert schedule.is_restricted_at(at("mon", "03:00")) is True
        assert schedule.is_restricted_at(at("sun", "14:00")) is True


class TestScheduleMidnightCrossing:
    """A window that wraps past midnight — the case an off-by-one loves."""

    schedule = cfg.Schedule(
        mode="inside", days=tuple(cfg.WEEKDAYS), start=dtime(22, 0), end=dtime(6, 0)
    )

    @pytest.mark.parametrize("when", ["22:00", "23:59", "00:00", "05:59"])
    def test_inside_the_wrapped_window(self, when):
        assert self.schedule.is_restricted_at(at("thu", when)) is True

    @pytest.mark.parametrize("when", ["06:00", "12:00", "21:59"])
    def test_outside_the_wrapped_window(self, when):
        assert self.schedule.is_restricted_at(at("thu", when)) is False


class TestScheduleParsing:
    def test_defaults_to_always(self):
        assert cfg.Schedule.parse(None, "z").mode == "always"

    def test_accepts_several_time_formats(self):
        s = cfg.Schedule.parse(
            {"mode": "outside", "from": "8:00", "to": "4:00PM"}, "z"
        )
        assert s.start == dtime(8, 0)
        assert s.end == dtime(16, 0)

    def test_rejects_unknown_mode(self):
        with pytest.raises(cfg.ConfigError, match="expected outside"):
            cfg.Schedule.parse({"mode": "sometimes"}, "z")

    def test_rejects_bad_weekday(self):
        with pytest.raises(cfg.ConfigError, match="not a weekday"):
            cfg.Schedule.parse({"days": ["funday"]}, "z")

    def test_windowed_mode_requires_both_times(self):
        with pytest.raises(cfg.ConfigError, match="needs both"):
            cfg.Schedule.parse({"mode": "outside", "from": "08:00"}, "z")

    def test_rejects_unparseable_time(self):
        with pytest.raises(cfg.ConfigError, match="cannot parse time"):
            cfg.Schedule.parse({"mode": "inside", "from": "half eight", "to": "9"}, "z")


# --- zones -----------------------------------------------------------------

class TestZoneConfig:
    base = {"id": "z1", "name": "Lab", "camera": "cam-1"}

    def test_rect_shorthand_becomes_a_polygon(self):
        zone = cfg.ZoneConfig.parse({**self.base, "rect": [0.1, 0.2, 0.5, 0.6]}, "z")
        assert zone.polygon == ((0.1, 0.2), (0.6, 0.2), (0.6, 0.8), (0.1, 0.8))

    def test_explicit_polygon_kept(self):
        pts = [[0.0, 0.0], [1.0, 0.0], [0.5, 1.0]]
        zone = cfg.ZoneConfig.parse({**self.base, "polygon": pts}, "z")
        assert len(zone.polygon) == 3

    def test_rejects_pixel_coordinates(self):
        # The commonest mistake: pasting pixels into a normalised field.
        with pytest.raises(cfg.ConfigError, match="outside 0-1"):
            cfg.ZoneConfig.parse({**self.base, "rect": [100, 200, 300, 400]}, "z")

    def test_rejects_degenerate_polygon(self):
        with pytest.raises(cfg.ConfigError, match=">=3 points"):
            cfg.ZoneConfig.parse({**self.base, "polygon": [[0.1, 0.1], [0.2, 0.2]]}, "z")

    def test_requires_a_camera(self):
        with pytest.raises(cfg.ConfigError, match="missing required key 'camera'"):
            cfg.ZoneConfig.parse({"id": "z1", "name": "Lab", "rect": [0, 0, 1, 1]}, "z")


# --- cameras ---------------------------------------------------------------

class TestCameraConfig:
    def test_password_is_masked_for_logging(self):
        cam = cfg.CameraConfig.parse(
            {
                "id": "c1",
                "name": "Gate",
                "source": "rtsp://admin:hunter2@192.168.1.64:554/Streaming/102",
            },
            "c",
        )
        redacted = cam.redacted_source()
        assert "hunter2" not in redacted
        assert "admin" in redacted and "192.168.1.64" in redacted

    def test_rejects_odd_rotation(self):
        with pytest.raises(cfg.ConfigError, match="0/90/180/270"):
            cfg.CameraConfig.parse(
                {"id": "c", "name": "n", "source": "webcam:0", "rotate": 45}, "c"
            )

    def test_rejects_impossible_fps(self):
        with pytest.raises(cfg.ConfigError, match="0 < fps"):
            cfg.CameraConfig.parse(
                {"id": "c", "name": "n", "source": "webcam:0", "fps": 0}, "c"
            )


# --- env expansion ---------------------------------------------------------

class TestEnvExpansion:
    def test_uses_default_when_unset(self, monkeypatch):
        monkeypatch.delenv("VG_TEST_ONLY", raising=False)
        assert cfg._expand("${VG_TEST_ONLY:fallback}", "w") == "fallback"

    def test_env_wins_over_default(self, monkeypatch):
        monkeypatch.setenv("VG_TEST_ONLY", "real")
        assert cfg._expand("${VG_TEST_ONLY:fallback}", "w") == "real"

    def test_missing_without_default_is_a_clear_error(self, monkeypatch):
        monkeypatch.delenv("VG_TEST_ONLY", raising=False)
        with pytest.raises(cfg.ConfigError, match="engine/.env"):
            cfg._expand("${VG_TEST_ONLY}", "cameras[0].source")

    def test_expands_inside_nested_structures(self, monkeypatch):
        monkeypatch.setenv("VG_TEST_ONLY", "x")
        out = cfg._expand({"a": [{"b": "${VG_TEST_ONLY}"}]}, "w")
        assert out == {"a": [{"b": "x"}]}


# --- the real engine.yaml --------------------------------------------------

@pytest.fixture(scope="module")
def loaded():
    return cfg.load()


class TestShippedConfig:
    """The committed engine.yaml must actually load."""

    def test_loads(self, loaded):
        assert loaded.cameras

    def test_ships_without_a_customer_name(self, loaded):
        # engine.yaml leaves site_name blank on purpose — the product is not
        # sold to one school. YAML reads a blank key as None, and str(None)
        # would print the word "None" under the product name in the console.
        assert loaded.site_name == ""

    def test_every_zone_points_at_a_real_camera(self, loaded):
        ids = {c.id for c in loaded.cameras}
        for zone in loaded.zones:
            assert zone.camera_id in ids

    def test_declared_model_weights_exist_on_disk(self, loaded):
        """Every model engine.yaml names must be a file on this machine.

        This checks the machine, not the code. The weights are 1.2 GB tracked
        out of band, so a fresh clone has none of them and CI never will. A
        checkout with nothing to check is not a failing checkout, so it skips
        with a reason rather than turning CI permanently red.

        It only skips when *no* weights are present. If some are there and
        others are not, that is a half-finished local install and still a real
        failure — which is the case this test was written to catch.
        """
        present = [m.name for m in loaded.models.values() if m.exists()]
        if not present:
            pytest.skip(
                "no model weights on this machine (1.2 GB, tracked out of "
                "band) - nothing to check"
            )
        missing = [m.name for m in loaded.models.values() if not m.exists()]
        assert not missing, f"engine.yaml points at missing weights: {missing}"

    def test_no_engine_files_are_referenced(self, loaded):
        # .engine is GPU- and TensorRT-locked; it is a build output, never the
        # configured artifact. Catch it here rather than on the workstation.
        bad = [m.name for m in loaded.models.values() if m.weights.suffix == ".engine"]
        assert not bad, f"config points at TensorRT engines: {bad}"

    def test_duplicate_camera_ids_rejected(self):
        with pytest.raises(cfg.ConfigError, match="duplicate camera id"):
            cfg._reject_duplicates(["a", "b", "a"], "camera")


class TestHours:
    """School hours bound what counts as an arrival."""

    def test_defaults_are_a_school_day(self):
        hours = cfg.HoursConfig.parse(None, "hours")
        assert hours.start == dtime(7, 30) and hours.end == dtime(15, 0)
        assert hours.late_cutoff == dtime(8, 0)

    def test_parses_the_shipped_shape(self):
        hours = cfg.HoursConfig.parse(
            {"from": "07:00", "to": "16:00", "late_cutoff": "08:15"}, "hours"
        )
        assert hours.start == dtime(7, 0)
        assert hours.end == dtime(16, 0)
        assert hours.late_cutoff == dtime(8, 15)

    def test_cutoff_outside_school_hours_is_rejected(self):
        # A cutoff before the day starts means nobody can ever be on time; one
        # after it ends means nobody can ever be late. Both are silent nonsense.
        with pytest.raises(cfg.ConfigError, match="must fall between"):
            cfg.HoursConfig.parse(
                {"from": "07:30", "to": "15:00", "late_cutoff": "06:00"}, "hours"
            )
        with pytest.raises(cfg.ConfigError, match="must fall between"):
            cfg.HoursConfig.parse(
                {"from": "07:30", "to": "15:00", "late_cutoff": "17:00"}, "hours"
            )

    def test_shipped_config_has_usable_hours(self, loaded):
        assert loaded.hours.start < loaded.hours.late_cutoff <= loaded.hours.end


# --- gate cameras ----------------------------------------------------------

BASE_CAMERA = {"id": "g1", "name": "Gate 1 in", "source": "rtsp://x/1"}


def camera(**extra):
    return cfg.CameraConfig.parse({**BASE_CAMERA, **extra}, "cameras[0]")


class TestGateCameras:
    """`gate` and `direction` are what give a plate read its meaning.

    Without them a pass is "a car went past something, somehow", which is not
    a record of anything. These tests pin the three ways that can go wrong:
    a guessed direction, a gate with no feature, and a feature with no gate.
    """

    def test_a_gate_camera_parses(self):
        cam = camera(gate=1, direction="entry", features=["vehicles"])

        assert cam.gate == 1
        assert cam.direction == "entry"
        assert cam.is_gate

    def test_direction_is_case_and_space_insensitive(self):
        assert camera(gate=2, direction="  EXIT ", features=["vehicles"]).direction == "exit"

    def test_both_is_refused_and_says_why(self):
        """The whole reason this field exists rather than being inferred.

        A single camera can guess direction from whether the plate grows or
        shrinks, and the project this technique came from calls that
        "noticeably less reliable". A guess deciding whether a car is recorded
        as arriving or leaving is exactly the untruth rule 4 forbids.
        """
        with pytest.raises(cfg.ConfigError, match="one camera per direction"):
            camera(gate=1, direction="both", features=["vehicles"])

    def test_an_unknown_direction_is_refused(self):
        with pytest.raises(cfg.ConfigError, match="expected one of"):
            camera(gate=1, direction="inwards", features=["vehicles"])

    def test_a_gate_number_must_be_positive(self):
        with pytest.raises(cfg.ConfigError, match="positive"):
            camera(gate=0, direction="entry", features=["vehicles"])

    def test_the_feature_without_a_gate_is_refused(self):
        """Half-configured is worse than not configured: the worker would run
        and have nowhere honest to file what it saw."""
        with pytest.raises(cfg.ConfigError, match="no gate/direction"):
            camera(features=["vehicles"])

    def test_a_gate_without_the_feature_is_refused(self):
        """Reads like a configured gate. Watches nothing."""
        with pytest.raises(cfg.ConfigError, match="watching nothing"):
            camera(gate=1, direction="entry")

    def test_every_other_camera_is_untouched(self):
        """The fields are additive. A camera written before Vehicle gate
        existed must parse exactly as it did, and not become a gate."""
        cam = camera(features=["attendance", "counting"])

        assert cam.gate is None
        assert cam.direction is None
        assert not cam.is_gate

    def test_the_shipped_config_has_one_gate_camera(self, loaded):
        gates = [c for c in loaded.cameras if c.is_gate]

        assert len(gates) == 1, "engine.yaml should ship exactly one gate camera"
        assert gates[0].direction == "entry"
        # There is no exit camera yet, and the Movements tab must say so
        # rather than print a paired figure it cannot compute (P6-FR-012).
        assert not [c for c in loaded.cameras if c.direction == "exit"]


class TestFeatureVocabulary:
    """A feature name the engine does not know must be refused at load.

    It used to be accepted and then silently do nothing: a camera configured
    for `weapon` rather than `weapons` ran no knife detection, for ever, and
    nothing anywhere said why. Refusing at parse time is the whole fix - the
    typo becomes a startup error naming the word.
    """

    def test_every_known_feature_parses(self):
        for name in sorted(cfg.FEATURES):
            extra = {"gate": 1, "direction": "entry"} if name == "vehicles" else {}
            assert name in camera(features=[name], **extra).features

    def test_an_unknown_feature_is_refused(self):
        with pytest.raises(cfg.ConfigError, match="weapon"):
            camera(features=["weapon"])

    def test_the_message_names_the_word_that_was_wrong(self):
        with pytest.raises(cfg.ConfigError) as raised:
            camera(features=["counting", "atendance"])

        assert "atendance" in str(raised.value)
        # And says what was expected, so the fix does not need this file.
        assert "attendance" in str(raised.value)

    def test_the_shipped_config_uses_only_known_features(self, loaded):
        for cam in loaded.cameras:
            assert set(cam.features) <= cfg.FEATURES, cam.id


class TestARateThatCannotWork:
    """A feature that cannot fire at the configured rate is refused.

    This is the same failure the closed `FEATURES` set prevents, reached from
    the other side. Knife detection opens an entry on three sightings inside
    one second, so at two frames a second the third sighting can never
    arrive: the camera is watched, the model is loaded, every screen says
    knife detection is running, and no entry can ever be written.

    Turning the rate down is the cheapest saving this product has, which is
    exactly why the features that cannot survive it need a floor.
    """

    def test_the_floor_matches_the_rule_it_came_from(self):
        """A copied number is only safe while something checks it.

        `MIN_ANALYTICS_HZ` restates a rule that lives in the weapons worker.
        If somebody relaxes CONFIRM_HITS or lengthens CONFIRM_SECONDS, this
        fails rather than leaving the floor quietly too high — or, worse,
        quietly too low.
        """
        from vg.features.weapons import CONFIRM_HITS, CONFIRM_SECONDS

        assert cfg.MIN_ANALYTICS_HZ["weapons"] == CONFIRM_HITS / CONFIRM_SECONDS

    def test_knife_detection_below_the_floor_is_refused(self):
        with pytest.raises(cfg.ConfigError, match="weapons"):
            camera(features=["weapons"], fps=2)

    def test_the_message_says_what_to_do_about_it(self):
        with pytest.raises(cfg.ConfigError) as raised:
            camera(features=["weapons"], fps=2)

        text = str(raised.value)
        assert "3" in text and "2" in text
        assert "raise the rate" in text.lower()

    def test_exactly_the_floor_is_allowed(self):
        """Three sightings in one second is possible at exactly 3/sec. The
        bar is 'can this ever fire', not 'is this comfortable'."""
        assert camera(features=["weapons"], fps=3).fps == 3

    def test_counting_has_no_floor(self):
        """Deliberately. Counting answers a question about a second, not
        about a frame, and a threshold for it would be invented."""
        assert camera(features=["counting"], fps=1).fps == 1

    def test_the_shipped_config_clears_every_floor(self, loaded):
        for cam in loaded.cameras:
            for feature, floor in cfg.MIN_ANALYTICS_HZ.items():
                if feature in cam.features:
                    assert cam.fps >= floor, cam.id


# --- alerts (P9) -----------------------------------------------------------

class TestAlertsConfig:
    """How the sender behaves. Who is told lives in the database, not here."""

    def test_the_shipped_file_loads_with_the_agreed_defaults(self):
        loaded = cfg.load().alerts
        assert loaded.enabled is True
        assert loaded.camera_offline_minutes == 5
        assert loaded.report_time == dtime(12, 0)
        assert loaded.retries == 3
        assert loaded.log_retention_days == 90
        assert loaded.send_draft_arabic is False
        assert loaded.console_url == ""

    def test_an_absent_block_is_the_defaults(self):
        assert cfg.AlertsConfig.parse(None, "alerts") == cfg.AlertsConfig()

    def test_an_unknown_key_is_refused(self):
        """A misspelt key is a setting somebody believes is on."""
        with pytest.raises(cfg.ConfigError, match="unknown key"):
            cfg.AlertsConfig.parse({"quiet_hours": "22:00"}, "alerts")

    def test_a_time_that_does_not_exist_is_refused(self):
        with pytest.raises(cfg.ConfigError, match="cannot parse time"):
            cfg.AlertsConfig.parse({"report_time": "25:00"}, "alerts")

    def test_zero_offline_minutes_is_refused(self):
        with pytest.raises(cfg.ConfigError, match="above zero"):
            cfg.AlertsConfig.parse({"camera_offline_minutes": 0}, "alerts")

    def test_a_link_a_phone_cannot_open_is_refused(self):
        with pytest.raises(cfg.ConfigError, match="http"):
            cfg.AlertsConfig.parse({"console_url": "192.168.1.20:5173"}, "alerts")

    def test_a_trailing_slash_on_the_console_url_is_dropped(self):
        parsed = cfg.AlertsConfig.parse(
            {"console_url": "http://192.168.1.20:5173/"}, "alerts")
        assert parsed.console_url == "http://192.168.1.20:5173"

    def test_no_secret_can_be_configured_here(self):
        """The keys live in .env. A token in engine.yaml is a token in git."""
        for key in ("gmail_user", "gmail_app_password", "api_key"):
            with pytest.raises(cfg.ConfigError, match="unknown key"):
                cfg.AlertsConfig.parse({key: "x"}, "alerts")


class TestStationsConfig:
    """How a work station decides somebody is there or has gone (spec 025)."""

    def test_the_defaults(self):
        c = cfg.StationsConfig.parse(None, "stations")
        assert (c.leave_confirm_seconds, c.return_confirm_seconds,
                c.gap_tolerance_seconds, c.stall_seconds, c.min_face_px) \
            == (8.0, 3.0, 2.0, 10.0, 80)

    def test_stations_is_a_feature_name(self):
        assert "stations" in cfg.FEATURES
        assert "stations" in camera(features=["stations"]).features

    def test_the_shipped_config_carries_the_block(self, loaded):
        # Mohamed's choice (15 Nov 2026): leaving shows within 1.5 s.
        assert loaded.stations.leave_confirm_seconds == 1.5
        assert loaded.stations.return_confirm_seconds == 1.5

    def test_values_are_read(self):
        c = cfg.StationsConfig.parse(
            {"leave_confirm_seconds": 12, "return_confirm_seconds": 4,
             "min_face_px": 60}, "stations")
        assert c.leave_confirm_seconds == 12.0 and c.min_face_px == 60

    @pytest.mark.parametrize("name", ["leave_confirm_seconds",
                                      "return_confirm_seconds",
                                      "gap_tolerance_seconds", "stall_seconds",
                                      "min_face_px"])
    @pytest.mark.parametrize("bad", [0, -1])
    def test_zero_and_negative_are_refused(self, name, bad):
        with pytest.raises(cfg.ConfigError, match=name):
            cfg.StationsConfig.parse({name: bad}, "stations")

    def test_a_word_instead_of_a_number_is_refused(self):
        with pytest.raises(cfg.ConfigError, match="stall_seconds"):
            cfg.StationsConfig.parse({"stall_seconds": "soon"}, "stations")

    def test_coming_back_cannot_take_longer_than_leaving(self):
        with pytest.raises(cfg.ConfigError, match="return_confirm_seconds"):
            cfg.StationsConfig.parse(
                {"leave_confirm_seconds": 3, "return_confirm_seconds": 5},
                "stations")


def test_stations_min_face_px_default_is_the_recognition_floor():
    """config.py cannot import cv2-backed faces.py, so it repeats the number;
    this is what keeps the two from drifting apart."""
    from vg.config import StationsConfig
    from vg.infer.faces import MIN_FACE_PIXELS

    assert StationsConfig().min_face_px == MIN_FACE_PIXELS


class TestRemoteConfig:
    """Remote access through a relay (spec 020)."""

    def test_off_by_default_and_when_the_block_is_absent(self):
        c = cfg.RemoteConfig.parse(None, "remote")
        assert c.enabled is False
        assert (c.port, c.public_url, c.app_origin) == (8002, "", "https://www.vision-guard.org")
        assert (c.tile_interval_s, c.tile_width, c.live_width, c.live_fps) == (0.5, 320, 720, 10.0)
        assert (c.live_views, c.live_view_seconds, c.daily_budget_mb) == (2, 120.0, 3500.0)

    def test_the_shipped_config_carries_the_block_switched_off(self, loaded):
        assert loaded.remote.enabled is False
        assert loaded.remote.app_origin == "https://www.vision-guard.org"

    def test_a_trailing_slash_is_dropped(self):
        c = cfg.RemoteConfig.parse(
            {"public_url": "https://site.shares.zrok.io/"}, "remote")
        assert c.public_url == "https://site.shares.zrok.io"

    @pytest.mark.parametrize("raw, words", [
        ({"port": 0}, "remote.port"),
        ({"port": 70000}, "remote.port"),
        ({"app_origin": "http://vision-guard.org"}, "remote.app_origin"),
        ({"app_origin": ""}, "remote.app_origin"),
        ({"public_url": "site.shares.zrok.io"}, "remote.public_url"),
        ({"daily_budget_mb": 0}, "remote.daily_budget_mb"),
        ({"live_views": "two"}, "remote.live_views"),
        ({"enabled": "yes"}, "remote.enabled"),
    ])
    def test_bad_values_are_refused_by_name(self, raw, words):
        with pytest.raises(cfg.ConfigError, match=words):
            cfg.RemoteConfig.parse(raw, "remote")


@pytest.mark.parametrize("origin, ok", [
    ("http://localhost:4173", True),
    ("http://127.0.0.1:4173", True),
    ("http://[::1]:4173", True),
    ("http://localhost", True),
    ("http://192.168.1.10:4173", False),
    ("http://localhost.evil.example", False),
    ("http://vision-guard.org", False),
])
def test_plain_http_app_origin_only_for_this_machine(origin, ok):
    """A local stand-in for the website while testing; nothing reachable from elsewhere."""
    if ok:
        assert cfg.RemoteConfig.parse({"app_origin": origin}, "remote").app_origin == origin
    else:
        with pytest.raises(cfg.ConfigError, match="remote.app_origin"):
            cfg.RemoteConfig.parse({"app_origin": origin}, "remote")


# --- VG_CONFIG / VG_DATA_DIR (empty start, E-D5) ----------------------------

def test_data_dir_defaults_to_engine_data(monkeypatch):
    monkeypatch.delenv("VG_DATA_DIR", raising=False)
    assert cfg.data_dir() == cfg.ENGINE_DIR / "data"


def test_data_dir_is_read_at_call_time_and_relative_means_repo(monkeypatch, tmp_path):
    monkeypatch.setenv("VG_DATA_DIR", str(tmp_path))
    assert cfg.data_dir() == tmp_path
    monkeypatch.setenv("VG_DATA_DIR", "somewhere/else")
    assert cfg.data_dir() == cfg.REPO_DIR / "somewhere" / "else"


def test_config_path_follows_vg_config(monkeypatch, tmp_path):
    monkeypatch.delenv("VG_CONFIG", raising=False)
    assert cfg.config_path() == cfg.ENGINE_DIR / "engine.yaml"
    yaml_file = tmp_path / "other.yaml"
    yaml_file.write_text("site_name: Elsewhere\ncameras: []\n", encoding="utf-8")
    monkeypatch.setenv("VG_CONFIG", str(yaml_file))
    assert cfg.config_path() == yaml_file
    loaded = cfg.load()
    assert loaded.site_name == "Elsewhere" and loaded.cameras == ()


def test_vg_data_dir_moves_every_storage_path_whatever_the_yaml_says(monkeypatch, tmp_path):
    yaml_file = tmp_path / "c.yaml"
    yaml_file.write_text(
        "storage:\n  database_url: sqlite:///engine/data/visionguard.db\n"
        "  clips_dir: engine/data/clips\n  footage_dir: engine/data/footage\n",
        encoding="utf-8")
    monkeypatch.delenv("VG_DATA_DIR", raising=False)
    plain = cfg.load(yaml_file)
    assert cfg.database_path(plain) == cfg.REPO_DIR / "engine" / "data" / "visionguard.db"

    root = tmp_path / "box"
    monkeypatch.setenv("VG_DATA_DIR", str(root))
    moved = cfg.load(yaml_file)
    assert moved.storage.clips_dir == root / "clips"
    assert moved.storage.footage_dir == root / "footage"
    assert cfg.database_path(moved) == root / "visionguard.db"
    # the fallback used when a config fails to load follows it too
    assert cfg.database_path() == root / "visionguard.db"


def test_session_runs_on_the_test_config_and_a_throwaway_data_dir():
    """conftest points both at test data, so a test never reads or writes the PC's own."""
    import os
    assert Path(os.environ["VG_CONFIG"]).name == "engine.test.yaml"
    assert cfg.data_dir() != cfg.ENGINE_DIR / "data"
    assert cfg.load().cameras, "the test config carries the test cameras"
