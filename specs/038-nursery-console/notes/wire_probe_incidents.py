"""Wire probe, slice 4 (audit round 1): real engine JSON vs the keys wire.ts reads.

Run:  cd E:/VG-nursery/engine && python -m pytest ../specs/038-nursery-console/notes/wire_probe_incidents.py -s -p no:cacheprovider
"""
from __future__ import annotations
import json, re, sys, tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

ENGINE = Path(__file__).resolve().parents[3] / "engine"
sys.path.insert(0, str(ENGINE)); sys.path.insert(0, str(ENGINE / "tests"))
from conftest import *  # noqa
import pytest
from test_incidents_api import (app, admin, teacher, today, recent, room_alert, pickup_row, unit,  # noqa
                                MODEL, CAIRO, vgconfig, FaceGallery, PersonLinks, PickupStore, SightingStore,
                                CameraStore, AlertStore, RoomStore, AreaStore, SceneStore, RollCallStore,
                                RoomRow, CameraRegistry, CameraConfig, LiveStore, camera_item_id)
from vg.events.sightings import Sighting

WIRE = Path(__file__).resolve().parents[3] / "web/src/services/wire.ts"
SRC = WIRE.read_text(encoding="utf-8")


def ts_fields(name):
    m = re.search(r"export interface %s(?: extends \w+)?\s*\{(.*?)\n\}" % name, SRC, re.S)
    body = re.sub(r"/\*.*?\*/", "", m.group(1), flags=re.S)
    return set(re.findall(r"^\s*(\w+)\??:", body, re.M))


def check(label, obj, tsname):
    got, want = set(obj), ts_fields(tsname)
    print(f"{label:22} engine-only={sorted(got - want)} ts-only={sorted(want - got)}")


@pytest.fixture
def parts():
    tmp = tempfile.TemporaryDirectory(); root = Path(tmp.name)
    gallery = FaceGallery(root / "g.db", model=MODEL, threshold=0.363)
    links = PersonLinks(root / "g.db")
    pickups = PickupStore(root / "g.db", root / "clips" / "pickup")
    sightings = SightingStore(root / "s.db", clock=CAIRO)
    cameras = CameraStore(root / "cameras.db")
    cameras.add("door-1", "Front door", "webcam:0", features=("counting",))
    long_ago = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for pid, name, kind in (("adam", "Adam Salem", "Child"), ("jana", "Jana Salem", "Child"),
                            ("late", "Late Kid", "Child"), ("mum", "Mona Salem", "Adult"),
                            ("sara", "Sara Teacher", "Staff")):
        gallery.add_person(pid, name, kind, created_at=long_ago)
        gallery.add_embedding(pid, unit(abs(hash(pid)) % 1000), MODEL)
    alerts = AlertStore(root / "alerts.db"); rooms = RoomStore(root / "rooms.db")
    areas = AreaStore(root / "areas.db"); scenes = SceneStore(root / "scenes.db")
    rollcalls = RollCallStore(root / "g.db")
    room = rooms.create(RoomRow(id="", name="Sunflowers", camera_id="door-1", polygon=((0, 0), (1, 0), (1, 1))), "admin")
    links.set_extra("adam", room_id=room.id)
    registry = CameraRegistry([CameraConfig.parse({"id": "door-1", "name": "Front door", "source": "webcam:0", "features": ["counting"]}, "door-1")])
    store = LiveStore(config=vgconfig.load(), registry=registry, gallery=gallery, sightings=sightings, cameras=cameras,
                      alerts_store=alerts, room_store=rooms, area_store=areas, scenes=scenes, pickup_store=pickups,
                      rollcall_store=rollcalls, links=links)
    yield SimpleNamespace(store=store, alerts=alerts, rooms=rooms, scenes=scenes, pickups=pickups, rollcalls=rollcalls,
                          room=room, root=root, sightings=sightings)
    for c in (rollcalls.close, pickups.close, links.close, cameras.close, sightings.close, rooms.close_db,
              areas.close_db, scenes.close_db, alerts.close_db, gallery.close):
        c()
    tmp.cleanup()


def test_probe(admin, teacher, parts):
    t = today(parts)
    alone = room_alert(parts); room_alert(parts, "ratio", ended=True)
    row = pickup_row(parts)
    sid = parts.scenes.open("door-1", recent(parts, 90))
    since = recent(parts, 300)
    parts.alerts.outage_open(camera_item_id("door-1", since), "door-1", since, since)
    # list exactly as api.ts: only from/to
    r = admin.get("/incidents", params={"from": t, "to": t}); print("LIST", r.status_code)
    L = r.json(); print(json.dumps(L["tiles"]))
    check("IncidentList", L, "IncidentList"); check("IncidentTiles", L["tiles"], "IncidentTiles")
    kinds = set()
    for i in L["items"]:
        check("Incident " + i["kind"], i, "Incident"); kinds.add(i["kind"])
        if i["acknowledged"]: check("IncidentAck", i["acknowledged"], "IncidentAck")
    print("KINDS", kinds, "STATUS", {i["status"] for i in L["items"]})
    print("LIST nodates", admin.get("/incidents").status_code, "teacher nodates", teacher.get("/incidents").status_code)
    print("TEACHER today", teacher.get("/incidents", params={"from": t, "to": t}).status_code)
    r = teacher.get("/incidents", params={"from": "2026-01-05", "to": "2026-01-05"}); print("TEACHER other day", r.status_code, r.text)
    print("TEACHER one", teacher.get(f"/incidents/{alone}").status_code, admin.get(f"/incidents/{alone}").status_code)
    # ack
    r = teacher.post(f"/incidents/{alone}/ack"); print("ACK teacher", r.status_code); check("Incident(ack)", r.json(), "Incident"); check("IncidentAck", r.json()["acknowledged"], "IncidentAck")
    print(" status", r.json()["status"], r.json()["acknowledged"])
    print("ACK again", admin.post(f"/incidents/{alone}/ack").status_code)
    print("ACK pickup id", admin.post(f"/incidents/pickup:{row.id}/ack").status_code)
    print("ACK danger id", admin.post(f"/incidents/intrusion:{sid}/ack").status_code)
    # note
    r = admin.put(f"/incidents/{alone}/note", json={"text": "Handled"}); print("NOTE admin", r.status_code); check("IncidentNote", r.json()["note"], "IncidentNote"); check("Incident(note)", r.json(), "Incident")
    print("NOTE clear", admin.put(f"/incidents/{alone}/note", json={"text": ""}).json()["note"])
    print("NOTE teacher", teacher.put(f"/incidents/{alone}/note", json={"text": "x"}).status_code)
    print("NOTE long", admin.put(f"/incidents/{alone}/note", json={"text": "x" * 1001}).status_code)
    print("EXPORT admin", admin.get("/incidents/export", params={"from": t, "to": t}).status_code,
          admin.get("/incidents/export", params={"from": t, "to": t}).headers.get("content-disposition"))
    print("EXPORT teacher", teacher.get("/incidents/export", params={"from": t, "to": t}).status_code)
    print("GET missing", admin.get("/incidents/nope").status_code)
    # tiles after ack
    L = admin.get("/incidents", params={"from": t, "to": t}).json(); print("TILES", L["tiles"])
    # attention id parity
    att = {a["id"] for a in admin.get("/attention").json()}; print("ATTENTION ids in list", att & {i["id"] for i in L["items"]}, "att-only", att - {i["id"] for i in L["items"]})
    # roll call
    print("CURRENT none", admin.get("/rollcalls/current").status_code, admin.get("/rollcalls/current").text)
    parts.sightings.record(Sighting("sara", "door-1", datetime.now(timezone.utc), 0.9, MODEL), force=True)
    r = teacher.post("/rollcalls"); print("START teacher", r.status_code)
    c = r.json(); check("RollCall", c, "RollCall")
    for m in c["members"]: check("RollMember " + m["kind"], m, "RollMember")
    for d in c["doors"]: check("RollDoor", d, "RollDoor")
    print(" reading", c["reading"], c["readingReason"], "doors", c["doors"], "unknown", c["unknownSeen"])
    print("START again", admin.post("/rollcalls").status_code, admin.post("/rollcalls").text[:200])
    cid = c["id"]
    print("CURRENT", teacher.get("/rollcalls/current").status_code)
    r = teacher.post(f"/rollcalls/{cid}/mark", json={"personId": "adam", "out": True}); print("MARK teacher", r.status_code)
    m = next(x for x in r.json()["members"] if x["personId"] == "adam"); print(" ", m)
    r = admin.post(f"/rollcalls/{cid}/mark", json={"personId": "adam", "out": False}); print("UNDO", r.status_code, next(x for x in r.json()["members"] if x["personId"] == "adam")["out"])
    print("MARK stranger", admin.post(f"/rollcalls/{cid}/mark", json={"personId": "zzz", "out": True}).status_code)
    r = teacher.post(f"/rollcalls/{cid}/add", json={"personId": "mum"}); print("ADD adult", r.status_code)
    parts.store.gallery.add_person("new1", "New Kid", "Child"); parts.store.gallery.add_embedding("new1", unit(5), MODEL)
    r = teacher.post(f"/rollcalls/{cid}/add", json={"personId": "new1"}); print("ADD child", r.status_code, [x["personId"] for x in r.json()["members"]][-1] if r.status_code == 200 else r.text)
    print("GET past while running teacher", teacher.get(f"/rollcalls/{cid}").status_code, "admin", admin.get(f"/rollcalls/{cid}").status_code)
    print("LIST has rollcall", [(i["kind"], i["status"], i["rollcallId"]) for i in admin.get("/incidents", params={"from": t, "to": t}).json()["items"] if i["kind"] == "rollCall"])
    r = teacher.post(f"/rollcalls/{cid}/end"); print("END teacher", r.status_code, r.json()["endedAt"] is not None, r.json()["endedBy"]); check("RollCall(end)", r.json(), "RollCall")
    print("END again", admin.post(f"/rollcalls/{cid}/end").status_code, "MARK ended", admin.post(f"/rollcalls/{cid}/mark", json={"personId": "adam", "out": True}).status_code)
    print("CURRENT after", admin.get("/rollcalls/current").text)
    print("LIST rollcall resolved", [(i["status"], i["acknowledged"]) for i in admin.get("/incidents", params={"from": t, "to": t}).json()["items"] if i["kind"] == "rollCall"])
    # doors
    for k in ("exit", "arrival", "pickup", "bogus"):
        print("DOOR", k, admin.put("/cameras/door-1/door", json={"kind": k}).status_code)
    admin.put("/cameras/door-1/door", json={"kind": "exit"})
    print("sources doorKind", [(s["id"], s.get("doorKind")) for s in admin.get("/sources").json()])
    w = admin.get("/cameras/wall"); print("wall", w.status_code, [(c.get("id"), c.get("doorKind")) for c in w.json().get("cameras", [])])
    c2 = admin.post("/rollcalls").json(); print("2nd call doors", c2["doors"], c2["reading"], c2["readingReason"])
    check("RollDoor", c2["doors"][0], "RollDoor") if c2["doors"] else None
    print("pickups kind exit?", admin.get("/pickups", params={"date": t, "kind": "exit"}).status_code)
