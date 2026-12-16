"""The licence decides what runs (spec 028): Pro features, camera places,
Ask, System Health, and who may paste a key.

Every store here is a real LiveStore with a real Licence on an in-memory
store, signed by a test key pair — no real key, no hardware serial.
"""

from __future__ import annotations

from datetime import date

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from vg import config as vgconfig
from vg.api import app as app_module
from vg.api import schemas as S
from vg.api.app import create_app
from vg.api.store import NoPlacesLeft, NotInPlan
from vg.ask.parser import Parsed
from vg.auth import deps as auth_deps
from vg.features.base import FeatureWorker
from vg.ingest.framebus import FrameBus
from vg.licence import FREE_PLACES, Licence, LicenceStore
from vg.licence import keys as K

PRIVATE = Ed25519PrivateKey.generate()
PUBLIC = PRIVATE.public_key()
SERIAL = "VG-3F7A-91C2"
UNTIL = date(2027, 12, 31)
EXPIRED_DAY = date(2028, 2, 15)


class Calendar:
    def __init__(self, day: date) -> None:
        self.day = day

    def __call__(self) -> str:
        return self.day.isoformat()


def key(kind="pro", until=UNTIL, serial=SERIAL) -> str:
    return K.sign(K.Key(kind, serial, until), PRIVATE)


class Watcher(FeatureWorker[int]):
    """Only records which cameras it was told to serve."""

    def __init__(self, bus, name="watcher"):
        super().__init__(name, bus, [], rate_hz=0)

    def analyse(self, frame) -> int:
        return 0


class Rig:
    """A LiveStore with a licence and recording workers, closed in order."""

    def __init__(self, tmp_path, plan="free"):
        from vg.api.live import LiveStore
        from vg.ingest.registry import CameraRegistry
        from vg.ingest.store import CameraStore

        self.bus = FrameBus()
        self.people = Watcher(self.bus, "people")
        self.patrol = Watcher(self.bus, "patrol")
        self.stations = Watcher(self.bus, "stations")
        self.vehicles = Watcher(self.bus, "vehicles")
        for w in (self.people, self.patrol, self.stations, self.vehicles):
            w.start()
        self.calendar = Calendar(date(2026, 11, 16))
        self.licence = Licence(LicenceStore(), (SERIAL, None), self.calendar, PUBLIC)
        if plan == "pro":
            assert self.licence.activate(key(), "test").outcome == "activated"
        self.store = LiveStore(
            vgconfig.load(), CameraRegistry([]),
            cameras=CameraStore(tmp_path / "roster.db"),
            people=self.people, patrol=self.patrol, stations=self.stations,
            vehicles=self.vehicles, licence=self.licence)
        self.store.reconcile_all()

    def add(self, cam_id, features=("counting",), **kw):
        return self.store.add_camera(S.AddCameraRequest(
            id=cam_id, name=cam_id, source=f"webcam:{abs(hash(cam_id)) % 1000}",
            features=list(features), **kw), "test")

    def expire(self):
        self.calendar.day = EXPIRED_DAY
        assert self.licence.tick() or True
        self.store.reconcile_all()

    def close(self):
        for w in (self.people, self.patrol, self.stations, self.vehicles):
            w.stop()
        self.store.cameras.close()
        self.bus.close()


@pytest.fixture
def free(tmp_path):
    rig = Rig(tmp_path, "free")
    yield rig
    rig.close()


@pytest.fixture
def pro(tmp_path):
    rig = Rig(tmp_path, "pro")
    yield rig
    rig.close()


# -- Pro features follow the plan (P14-FR-740, -741) -------------------------

def test_free_refuses_switching_on_a_pro_feature(free):
    with pytest.raises(NotInPlan, match="Work stations is not in the Free plan"):
        free.add("desk", ["stations"])
    assert free.store.cameras.all() == []


def test_free_features_run_on_free(free):
    free.add("hall", ["counting", "intrusion"])
    assert free.people.serves("hall")


def test_pro_runs_stations_and_an_expired_licence_pauses_them(pro):
    pro.add("desk", ["counting", "stations"])
    assert pro.stations.serves("desk")
    pro.expire()
    assert not pro.stations.serves("desk")
    assert pro.people.serves("desk"), "pausing stations must not stop counting (rule 9)"
    stored = {c.id: c for c in pro.store.cameras.all()}
    assert "stations" in stored["desk"].features, "the setting is kept"
    assert pro.licence.activate(key("renew", date(2029, 1, 1)), "test").outcome == "activated"
    pro.store.reconcile_all()
    assert pro.stations.serves("desk")


def test_activation_through_the_store_starts_the_feature_without_a_restart(free):
    free.add("desk", ["counting"])
    answer = free.store.activate_licence("admin", S.ActivateLicenceRequest(key=key()))
    assert answer.outcome == "activated" and answer.licence.plan == "pro"
    free.store.edit_camera("desk", S.EditCameraRequest(features=["counting", "stations"]))
    assert free.stations.serves("desk")


def test_a_feature_already_set_stays_set_and_an_edit_is_not_refused(pro):
    pro.add("desk", ["counting", "stations"])
    pro.expire()
    result = pro.store.edit_camera("desk", S.EditCameraRequest(name="Front desk"))
    assert result.camera.name == "Front desk"
    note = next(n for n in result.feature_notes if n.feature == "stations")
    assert not note.running and "paused" in note.reason
    with pytest.raises(NotInPlan):
        pro.add("other", ["stations"])


def test_plate_reading_is_gated_by_name_not_by_the_wanted_set(free):
    from vg.config import CameraConfig

    gate = CameraConfig.parse({"id": "g1", "name": "Gate", "source": "webcam:0",
                               "features": ["vehicles"], "gate": 1,
                               "direction": "entry"}, "g1")
    notes = free.store._apply_features(gate)
    assert not free.vehicles.serves("g1")
    assert any(n.feature == "vehicles" and not n.running for n in notes)


# -- camera places (P14-FR-710 … -714) ---------------------------------------

def test_free_refuses_the_eleventh_camera_with_the_numbers(free):
    for i in range(FREE_PLACES):
        free.add(f"c{i:02d}")
    with pytest.raises(NoPlacesLeft, match=r"needs 1, 0 left \(10 of 10 in use\)"):
        free.add("c10")
    free.add("c00")  # re-adding a switched-on camera needs no place


def test_switching_a_camera_on_needs_a_place(free):
    for i in range(FREE_PLACES):
        free.add(f"c{i:02d}")
    free.store.edit_camera("c09", S.EditCameraRequest(enabled=False))
    free.add("c10")
    with pytest.raises(NoPlacesLeft):
        free.store.edit_camera("c09", S.EditCameraRequest(enabled=True))


def test_a_recorder_with_more_channels_than_places_adds_what_fits(free):
    for i in range(7):
        free.add(f"c{i:02d}")
    outcomes = free.store.bulk_add(S.BulkAddRequest(cameras=[
        S.AddCameraRequest(id=f"ch{i:02d}", name=f"ch{i:02d}", source=f"webcam:{100 + i}",
                           features=["counting"]) for i in range(16)]), "test")
    assert [o.ok for o in outcomes].count(True) == 3
    assert "Not enough camera places" in outcomes[3].error


def test_pro_has_no_camera_limit(pro):
    for i in range(FREE_PLACES + 2):
        pro.add(f"c{i:02d}")
    assert pro.store.licence().places_allowed is None


def test_an_expired_box_keeps_the_first_ten_detecting(pro):
    for i in range(12):
        pro.add(f"c{i:02d}")
    pro.expire()
    served = [f"c{i:02d}" for i in range(12) if pro.people.serves(f"c{i:02d}")]
    assert served == [f"c{i:02d}" for i in range(10)]
    assert not pro.patrol.serves("c11"), "face patrol stops on an over-limit camera too"
    assert "c11" in pro.store.registry.workers, "the camera itself keeps capturing"

    licence = pro.store.licence()
    assert (licence.places_allowed, licence.places_in_use, licence.places_over) == (10, 12, 2)
    views = {v.id: v for v in pro.store.sources()}
    assert views["c11"].over_limit and not views["c00"].over_limit
    assert pro.store.camera_view("c11").over_limit
    assert pro.store.camera_view("c11").offline_reason != "disabled"

    pro.store.remove_camera("c03", "test")
    assert pro.people.serves("c10"), "a freed place lets the next camera run"
    assert not pro.people.serves("c11")


def test_the_wall_says_over_limit_and_not_in_plan_never_zero(pro):
    for i in range(11):
        pro.add(f"c{i:02d}", ["counting"])
    pro.expire()
    pro.store._wall_extras_cache = None
    entries = {e.id: e for e in pro.store.camera_wall().cameras}
    assert entries["c10"].over_limit and not entries["c00"].over_limit

    # The readings a live tile would carry (no camera is really streaming here).
    extras = {"plates": {}, "unknown": {}, "zones": {}, "stations": {},
              "licence": pro.licence.snapshot()}
    over, _ = pro.store._wall_readings(
        pro.store._config_for("c10"), "ok", ["counting"], extras)
    assert [(r.kind, r.reason) for r in over] == [("unavailable", "over_limit")]
    paused, _ = pro.store._wall_readings(
        pro.store._config_for("c00"), "ok", ["stations"], extras)
    assert [(r.kind, r.reason) for r in paused] == [("unavailable", "paused")]


# -- Ask (P14-FR-743, -744) --------------------------------------------------

class PlatesParser:
    leaves_site = False

    def __init__(self, query="vehicles_inside", tokens=3450):
        self.query, self.tokens, self.last_tokens = query, tokens, None

    def parse(self, masked):
        self.last_tokens = self.tokens
        return Parsed(query=self.query)


def test_ask_on_free_is_limited_and_on_pro_unlimited(free, pro):
    assert free.store.ask_usage().plan == "limited"
    assert free.store.ask_usage().allowance == vgconfig.load().ask.daily_tokens
    assert pro.store.ask_usage().plan == "unlimited"
    pro.expire()
    assert pro.store.ask_usage().plan == "limited"


def test_a_plates_question_on_free_is_not_in_the_plan_and_costs_nothing(free):
    before = free.store.ask_usage().used
    answer = free.store.ask("which cars are inside", "admin", parser=PlatesParser())
    assert answer.outcome is S.AskOutcome.UNSUPPORTED
    assert answer.note.code == "ask.notInPlan"
    assert free.store.ask_usage().used == before

    it = free.store.ask("which cars are inside", "it", parser=PlatesParser(), role="it")
    assert it.note.code == "ask.notSetUp"


def test_other_questions_on_free_are_still_charged(free):
    before = free.store.ask_usage().used
    free.store.ask("how many people", "admin", parser=PlatesParser("headcount", 900))
    assert free.store.ask_usage().used == before + 900


def test_a_plates_question_on_pro_is_answered_and_charged(pro):
    before = pro.store.ask_usage().used
    answer = pro.store.ask("which cars are inside", "admin", parser=PlatesParser())
    assert answer.note is None or answer.note.code != "ask.notInPlan"
    assert pro.store.ask_usage().used == before + 3450


# -- System Health (P14-FR-745) ----------------------------------------------

def stages(store):
    return {s.key: s for s in store.health().pipeline}


def test_health_on_free_is_calm_about_what_was_never_bought(free):
    rows = stages(free.store)
    assert rows["licence"].healthy and "Free plan" in rows["licence"].detail
    # The nursery's Health list has no Plate reading or Work stations row
    # (spec 038); the stage methods still explain the licence.
    assert "vehicles" not in rows and "stations" not in rows
    vehicles = free.store._vehicles_stage()
    assert vehicles.healthy and "not in the Free plan" in vehicles.detail
    assert free.store._stations_stage().healthy


def test_health_warns_when_pro_has_ended(pro):
    for i in range(11):
        pro.add(f"c{i:02d}")
    pro.expire()
    rows = stages(pro.store)
    assert not rows["licence"].healthy and "1 camera beyond" in rows["licence"].detail
    stations = pro.store._stations_stage()
    assert not stations.healthy and "paused" in stations.detail
    capabilities = {c.key: c for c in pro.store.capabilities()}
    assert "paused" in (capabilities["vehicles"].reason or "")


def test_a_store_without_a_licence_narrows_nothing(bare_live_store):
    assert bare_live_store._feature_included("vehicles")
    assert bare_live_store.licence().problem


# -- the endpoints and who may use them (P14-FR-726, -742) --------------------

def test_licence_writes_are_admin_only_and_reads_are_open():
    assert "/licence" in auth_deps.ADMIN_WRITE_PREFIXES
    assert "/licence" not in auth_deps.ADMIN_PREFIXES
    assert auth_deps.requires_admin("POST", "/licence/activate")
    assert not auth_deps.requires_admin("GET", "/licence")


def test_it_reads_the_licence_and_cannot_activate(free, authed):
    app_module.set_store(free.store)
    app = create_app()
    it = authed(app, "it")
    body = it.get("/licence").json()
    assert body["plan"] == "free" and body["serial"] == SERIAL
    assert {f["feature"]: f["status"] for f in body["features"]}["vehicles"] == "not_in_plan"
    assert it.post("/licence/activate", json={"key": key()}).status_code == 403


def test_admin_activates_and_every_refusal_is_a_normal_answer(free, authed):
    app_module.set_store(free.store)
    admin = authed(create_app(), "admin")
    damaged = admin.post("/licence/activate", json={"key": "VGK1-NOPE"})
    assert damaged.status_code == 200 and damaged.json()["outcome"] == "damaged"
    other = admin.post("/licence/activate", json={"key": key(serial="VG-0000-0001")}).json()
    assert other["outcome"] == "other_box" and other["otherSerial"] == "VG-0000-0001"
    ok = admin.post("/licence/activate", json={"key": key()}).json()
    assert ok["outcome"] == "activated" and ok["licence"]["plan"] == "pro"
    audit = [e for e in free.store.audit(100) if e.action == "licence.activate"]
    assert len(audit) == 3
    assert all(key()[:20] not in (e.detail or "") for e in audit), "the key is never logged"


def test_a_refused_camera_add_is_a_422_with_the_reason(free, authed):
    app_module.set_store(free.store)
    admin = authed(create_app(), "admin")
    r = admin.post("/sources", json={"name": "Desk", "source": "webcam:7",
                                     "features": ["stations"]})
    assert r.status_code == 422 and "not in the Free plan" in r.json()["detail"]


def test_the_demo_store_never_claims_pro(authed):
    from fixture_store import MockStore

    app_module.set_store(MockStore())
    admin = authed(create_app(), "admin")
    body = admin.get("/licence").json()
    assert body["plan"] == "free" and "demo" in body["problem"]
    assert admin.post("/licence/activate", json={"key": key()}).status_code == 503


# -- review fixes, 16 Nov 2026 -------------------------------------------------

def test_a_features_only_edit_reaches_the_running_copy(pro):
    """Regression: an edit that did not reopen the stream left the registry's
    copy of the camera with the old features, so the NEXT edit (a rename)
    put them back, and reconcile_all re-applied the stale ones."""
    pro.add("hall", ["counting"])
    pro.store.edit_camera("hall", S.EditCameraRequest(features=["counting", "stations"]))
    assert pro.store.registry.worker("hall").config.features == ("counting", "stations")
    pro.store.edit_camera("hall", S.EditCameraRequest(name="Main hall"))
    assert {c.id: c for c in pro.store.cameras.all()}["hall"].features == ("counting", "stations")
    pro.store.reconcile_all()
    assert pro.stations.serves("hall")


def test_a_worker_is_narrowed_the_moment_it_starts(free):
    """app.py trims each worker as it is built, before the store exists."""
    from vg.api.app import _licence_trim
    from vg.config import CameraConfig

    roster = [CameraConfig.parse({"id": f"c{i:02d}", "name": f"c{i:02d}",
                                  "source": f"webcam:{i}", "features": ["counting"]},
                                 f"c{i:02d}") for i in range(12)]
    plates = Watcher(free.bus, "plates")
    people = Watcher(free.bus, "people2")
    for w in (plates, people):
        for c in roster:
            w.watch(c.id)
        w.start()
    try:
        _licence_trim(free.licence, roster, plates, "vehicles")
        _licence_trim(free.licence, roster, people, None)
        assert not any(plates.serves(c.id) for c in roster)
        assert [c.id for c in roster if people.serves(c.id)] == [f"c{i:02d}" for i in range(10)]
    finally:
        plates.stop()
        people.stop()


def test_expired_health_names_every_paused_feature_and_days_read_well(pro):
    pro.expire()
    detail = stages(pro.store)["licence"].detail
    assert "Car plates" in detail and "Work stations" in detail
    pro.calendar.day = date(2027, 12, 30)
    pro.licence.store.set_mark("2027-12-30")
    assert "1 day left." in stages(pro.store)["licence"].detail
