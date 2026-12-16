"""Pickup alerts, Home's attention items and the health rows (spec 038,
slice 3, S3-T006; contracts/pickup-api.md).

What can lie here: a child's or an adult's name in a message that leaves the
building, a not-allowed alert held for quiet hours, a rule that an existing
database never got, a Home item that stays after a teacher checked the row,
and a health row that claims a model nobody supplied. Every vector is
generated.
"""

from __future__ import annotations

import sqlite3
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from vg import config as vgconfig
from vg.alerts import catalogue, events, providers
from vg.alerts.service import AlertService
from vg.alerts.store import AlertStore, DEFAULT_RULES
from vg.api import app as app_module
from vg.api.live import LiveStore
from fixture_store import MockStore
from vg.clock import FixedClock
from vg.config import AlertsConfig, CameraConfig
from vg.events.pickups import PickupStore
from vg.events.sightings import SightingStore
from vg.identity.gallery import FaceGallery
from vg.identity.links import PersonLinks
from vg.ingest.registry import CameraRegistry
from vg.ingest.store import CameraStore

NOW = datetime(2026, 12, 15, 14, 30, tzinfo=timezone.utc)
MODEL = "sface-2021dec"
KINDS = ("pickupNotAllowed", "pickupNotSure")


class Courier:
    def __init__(self):
        self.sent: list[tuple[str, str]] = []

    def send(self, message, destination):
        self.sent.append((destination, message.body))
        return providers.SendResult.accepted(f"SM{len(self.sent)}")


def drain(service, passes=20):
    for _ in range(passes):
        service.step()


@pytest.fixture
def world(tmp_path, monkeypatch):
    for name in ("GMAIL_USER", "GMAIL_APP_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    store = AlertStore(tmp_path / "alerts.db")
    courier = Courier()
    service = AlertService(AlertsConfig(), store, None,
                           FixedClock(offset_minutes=180),
                           senders=lambda channel: courier)
    service.bind(camera_name=lambda cid: {"door-1": "Front door"}.get(cid))
    store.add_recipient("email", "head@school.example", "Head")
    yield store, service, courier


def alert(kind="notAllowed", **over):
    args = dict(kind=kind, row_id="r1", camera_id="door-1", at=NOW)
    args.update(over)
    return events.pickup_alert(**args)


class TestKinds:
    def test_the_two_kinds_exist_and_default_in_app_only(self):
        for kind in KINDS:
            assert kind in events.KINDS
            assert [r for r in DEFAULT_RULES if r[0] == kind] == [
                (kind, 1, 0, 0, None, None, None)]

    def test_an_existing_database_gets_the_rules(self, tmp_path):
        path = tmp_path / "old.db"
        AlertStore(path).close_db()
        conn = sqlite3.connect(path)
        conn.execute("DELETE FROM alert_rule WHERE kind LIKE 'pickup%'")
        conn.commit()
        conn.close()
        reopened = AlertStore(path)
        for kind in KINDS:
            rule = reopened.rules()[kind]
            assert rule.in_app is True and rule.email is False and rule.push is False
        reopened.close_db()

    def test_no_name_fact_is_allowed_and_one_is_refused(self):
        assert not {"child", "adult", "person", "name"} & events.ALLOWED_FACTS
        assert alert().facts == {}
        with pytest.raises(ValueError, match="not allowed"):
            events.AlertEvent(kind="pickupNotAllowed",
                              template="pickup.notAllowed", event_key="k",
                              at=NOW, facts={"child": "Adam"})

    def test_a_wrong_pickup_kind_is_refused(self):
        with pytest.raises(ValueError):
            alert("unknown")

    def test_one_key_per_row_and_kind(self):
        assert alert().event_key == "pickup:r1:notAllowed"
        assert alert(row_id="r2").event_key != alert().event_key
        assert alert("notSure").event_key != alert().event_key


class TestMessage:
    def build(self, event, language="en"):
        return catalogue.build(event, language, clock=FixedClock(offset_minutes=180),
                               send_draft_arabic=True)

    @pytest.mark.parametrize("kind", ("notAllowed", "notSure"))
    @pytest.mark.parametrize("language", ("en", "ar"))
    def test_it_says_the_door_and_the_time_and_nothing_else(self, kind, language):
        event = events.pickup_alert(kind, "r1", "door-1", NOW)
        body = self.build(event, language).body
        assert "{" not in body and "}" not in body
        assert "Adam" not in body and "Mona" not in body
        assert "clip" not in body.lower() and "http" not in body.lower()

    def test_the_wording_is_in_the_pages_labels_and_push_titles(self):
        for kind in KINDS:
            assert catalogue.PAGES[kind] == "pickup"
            assert catalogue.LABELS[kind]["en"] and catalogue.LABELS[kind]["ar"]
        for template in ("pickup.notAllowed", "pickup.notSure"):
            assert catalogue.PUSH_TITLES[template]["en"]
            assert catalogue.PUSH_TITLES[template]["ar"]


class TestDelivery:
    def test_not_allowed_is_urgent_and_not_sure_is_not(self):
        urgent = AlertService._urgent
        assert urgent(alert("notAllowed")) is True
        assert urgent(alert("notSure")) is False

    def test_the_service_hook_sends_when_the_rule_is_on(self, world):
        store, service, courier = world
        store.update_rule("pickupNotAllowed", email=True)
        service.on_pickup_alert("r1", "door-1", NOW, "notAllowed")
        drain(service)
        assert len(courier.sent) == 1
        body = courier.sent[0][1]
        assert "Front door" in body and "Adam" not in body

    def test_nothing_goes_out_while_the_rule_is_off(self, world):
        _store, service, courier = world
        service.on_pickup_alert("r1", "door-1", NOW, "notSure")
        drain(service)
        assert courier.sent == []

    def test_the_same_row_sends_once(self, world):
        store, service, courier = world
        store.update_rule("pickupNotSure", email=True)
        for _ in range(2):
            service.on_pickup_alert("r1", "door-1", NOW, "notSure")
        drain(service)
        assert len(courier.sent) == 1


# ---------------------------------------------------------------------------
# Home and Health, through the live store
# ---------------------------------------------------------------------------

def unit(seed):
    v = np.random.default_rng(seed).normal(size=128).astype(np.float32)
    return v / np.linalg.norm(v)


def decision(day, **over):
    base = dict(kind="pickup", camera_id="door-1",
                at=datetime.now(timezone.utc), local_date=day,
                child_id="adam", child_name="Adam Salem", adult_id="mum",
                adult_name="Mona Salem", relation="mother", family="Salem",
                result="notAuthorised", reason="notLinked", reason_date=None,
                sure=True, child_score=0.8, adult_score=0.8, picture=None)
    base.update(over)
    return SimpleNamespace(**base)


@pytest.fixture
def parts():
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    gallery = FaceGallery(root / "g.db", model=MODEL, threshold=0.363)
    links = PersonLinks(root / "g.db")
    pickups = PickupStore(root / "g.db", root / "clips" / "pickup")
    sightings = SightingStore(root / "s.db", clock=180)
    cameras = CameraStore(root / "cameras.db")
    cameras.add("door-1", "Front door", "webcam:0", features=("counting",))
    alerts = AlertStore(root / "alerts.db")
    for pid, name, kind in (("adam", "Adam Salem", "Child"),
                            ("mum", "Mona Salem", "Adult")):
        gallery.add_person(pid, name, kind,
                           created_at=datetime(2026, 1, 1, tzinfo=timezone.utc))
        gallery.add_embedding(pid, unit(abs(hash(pid)) % 1000), MODEL)
    registry = CameraRegistry([CameraConfig.parse(
        {"id": "door-1", "name": "Front door", "source": "webcam:0",
         "features": ["counting"]}, "door-1")])
    store = LiveStore(config=vgconfig.load(), registry=registry, gallery=gallery,
                      sightings=sightings, cameras=cameras, alerts_store=alerts,
                      pickup_store=pickups, links=links)
    yield SimpleNamespace(store=store, pickups=pickups, alerts=alerts)
    for closer in (pickups.close, links.close, cameras.close, sightings.close,
                   alerts.close_db, gallery.close):
        closer()
    tmp.cleanup()


@pytest.fixture
def app(user_store, parts):
    from vg.api.app import create_app

    app_module.set_store(parts.store)
    application = create_app()
    application.state.users = user_store
    yield application
    app_module.set_store(MockStore())


@pytest.fixture
def admin(app, authed):
    return authed(app, role="admin")


def seed(parts, **over):
    return parts.pickups.record(decision(parts.store.site_today(), **over))


def pickup_items(client):
    return [i for i in client.get("/attention").json() if i["kind"] == "pickup"]


class TestAttention:
    def test_a_not_allowed_row_is_critical_and_names_only_the_door(self, admin, parts):
        row = seed(parts)
        (item,) = pickup_items(admin)
        assert item["id"] == f"pickup:{row.id}"
        assert item["severity"] == "critical"
        assert item["title"] == "Front door"
        assert item["target"] == "pickup" and item["targetId"] == row.id
        assert item["note"]["code"] == "attention.pickup.notAllowed"
        assert "Adam" not in str(item) and "Mona" not in str(item)

    def test_a_not_sure_row_is_a_warning(self, admin, parts):
        seed(parts, result="notSure", reason="noAdult", adult_id=None,
             adult_name=None, sure=False)
        (item,) = pickup_items(admin)
        assert item["severity"] == "warn"
        assert item["note"]["code"] == "attention.pickup.notSure"

    def test_an_authorised_row_is_never_an_item(self, admin, parts):
        seed(parts, result="authorised", reason=None)
        assert pickup_items(admin) == []

    def test_a_check_takes_the_item_off(self, admin, parts):
        row = seed(parts)
        assert len(pickup_items(admin)) == 1
        assert admin.post(f"/pickups/{row.id}/check").status_code == 200
        assert pickup_items(admin) == []

    def test_an_acknowledgement_takes_the_item_off_and_is_audited(self, admin, parts):
        row = seed(parts)
        r = admin.post(f"/attention/pickup:{row.id}/ack")
        assert r.status_code == 200, r.text
        assert pickup_items(admin) == []
        assert any(e.action == "attention.ack" and e.subject == f"pickup:{row.id}"
                   for e in parts.store.audit(50))

    def test_the_setting_row_in_app_off_hides_the_kind(self, admin, parts):
        parts.alerts.update_rule("pickupNotAllowed", in_app=False)
        seed(parts)
        assert pickup_items(admin) == []

    def test_yesterdays_row_is_not_on_home(self, admin, parts):
        seed(parts, at=datetime.now(timezone.utc) - timedelta(days=2))
        assert pickup_items(admin) == []


class TestHealth:
    def rows(self, client):
        return {p["key"]: p for p in client.get("/system/health").json()["pipeline"]}

    def test_the_age_engine_is_off_never_red(self, admin):
        row = self.rows(admin)["pickupAgeEngine"]
        assert row["detail"] == "Off · no model supplied"
        assert row["severity"] == "info" and row["healthy"] is True

    def test_the_pickup_row_is_real_not_a_stub(self, admin, parts):
        row = self.rows(admin)["pickup"]
        assert "not running yet" not in row["detail"].lower()
        assert row["detail"].startswith("Not running")
        parts.store.pickup_error = "no face model"
        row = self.rows(admin)["pickup"]
        assert row["severity"] == "critical" and "no face model" in row["detail"]
