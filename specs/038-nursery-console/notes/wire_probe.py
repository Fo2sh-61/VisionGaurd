"""Wire probe (audit round 1): real engine JSON vs the keys wire.ts reads.

Run:  cd E:/VG-nursery/engine && python -m pytest ../specs/038-nursery-console/notes/wire_probe.py -s -p no:cacheprovider
Uses the fixtures of tests/test_rooms_api.py (throwaway stores, in-process TestClient).
"""
from __future__ import annotations
import json, re, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[3] / "engine"
sys.path.insert(0, str(ENGINE))
sys.path.insert(0, str(ENGINE / "tests"))

from conftest import *  # noqa
from test_rooms_api import (parts, app, admin, teacher, make, go_live, reading, body, MockStore,  # noqa
                            ALL_DAY, CountRange, RoomSources, RoomBody)
from vg.features.rooms import RoomReading, RoomsResult  # noqa
from vg.api import app as app_module  # noqa
from fastapi.testclient import TestClient  # noqa

WIRE = Path(__file__).resolve().parents[3] / "web/src/services/wire.ts"


def ts_fields(name):
    src = WIRE.read_text(encoding="utf-8")
    m = re.search(r"export interface %s\s*\{(.*?)\n\}" % name, src, re.S)
    body = re.sub(r"/\*.*?\*/", "", m.group(1), flags=re.S)
    return set(re.findall(r"^\s*(\w+)\??:", body, re.M))


def check(label, obj, tsname):
    got, want = set(obj), ts_fields(tsname)
    print(f"{label:28} engine-only={sorted(got - want)} ts-only={sorted(want - got)}")
    return got, want


def test_probe(admin, parts):
    store, rooms = parts[0], parts[1]
    room = make(admin, watched=ALL_DAY)
    rid = room["id"]
    marks = [{"footY": 0.4, "height": 0.2, "cm": 100}, {"footY": 0.8, "height": 0.4, "cm": 100}]
    r = admin.post(f"/rooms/{rid}/ruler", json={"marks": marks}); print("ruler", r.status_code, r.text[:200])
    admin.post(f"/rooms/{rid}/count", json={"children": 8})
    now = datetime.now(timezone.utc)
    rooms.change_state(rid, "withTeacher", now - timedelta(minutes=30))
    rooms.change_state(rid, "alone", now - timedelta(minutes=10))
    rooms.change_state(rid, "cantConfirm", now - timedelta(minutes=5))
    rooms.raise_alert(rid, "alone", now - timedelta(minutes=10), now - timedelta(minutes=10))
    rooms.raise_alert(rid, "ratio", now - timedelta(minutes=6), now - timedelta(minutes=6))
    hl0 = admin.get("/system/health").json()
    print("HEALTH before worker", [(p["key"], p["detail"], p["severity"]) for p in hl0["pipeline"] if p["key"] in ("rooms","roomAgeEngine")])
    worker = go_live(parts)
    worker.reading = reading(rid, "cantConfirm", children=CountRange(7, 9),
        sources=RoomSources(CountRange(8, 10), CountRange(7, 9), "fewWalking", 2, 1, "agree"),
        below_target=True)
    worker.bodies = (RoomBody(0.2, 0.2, 0.1, 0.3, "child"),)
    print("ROOM", json.dumps(admin.get(f"/rooms/{rid}").json(), indent=1))
    rm = admin.get("/rooms").json()[0]
    check("Room", rm, "Room")
    check("RoomSources", rm["sources"], "RoomSources")
    check("TeacherCount", rm["sources"]["teacherSaid"], "TeacherCount")
    if rm["ruler"]:
        check("Ruler", rm["ruler"], "Ruler"); check("RulerMark", rm["ruler"]["marks"][0], "RulerMark")
    check("RoomSegment", rm["today"][0], "RoomSegment")
    s = admin.get("/rooms/summary").json(); check("RoomsSummary", s, "RoomsSummary")
    h = admin.get(f"/rooms/{rid}/history?days=7").json(); check("RoomDay", h[0], "RoomDay")
    if s["supervisionDays"]: check("summary.day", s["supervisionDays"][0], "RoomDay")
    tl = admin.get(f"/rooms/{rid}/timeline?date={now.date().isoformat()}"); print("timeline", tl.status_code, tl.json()[:1])
    att = admin.get("/attention"); print("attention", att.status_code)
    items = [i for i in att.json() if i["kind"] == "room"]
    print("ATTENTION", json.dumps(items, indent=1))
    for i in items:
        check("AttentionItem", i, "AttentionItem")
    # overlay
    det = admin.get("/cameras/cam-a/detections?feature=rooms"); print("detections", det.status_code, det.text[:400])
    # overlay: exercise the Box type directly
    boxes = store._boxes("cam-a", "rooms") if hasattr(store, "_boxes") else None
    print("boxes", [b.model_dump(by_alias=True) for b in boxes] if boxes else boxes)
    # alert rules
    rules = admin.get("/settings/alerts"); print("alerts", rules.status_code, [r["kind"] for r in rules.json()["rules"]])
    from urllib.parse import quote
    oid = [i for i in items if i["severity"] == "critical"][0]["id"]
    a = admin.post(f"/attention/{quote(oid, safe='')}/ack"); print("ACK", a.status_code, a.text[:120])
    after = [i["id"] for i in admin.get("/attention").json() if i["kind"] == "room"]
    print("after ack", after)
    mk = admin.post(f"/rooms/{rid}/ruler/mark"); print("MARK", mk.status_code, mk.text[:200])


def test_probe_bodies(admin, teacher, parts):
    """Round 3: bodies exactly as api.ts builds them (camelCase, undefined dropped by JSON)."""
    store, rooms = parts[0], parts[1]
    poly = [{"x": 0.1, "y": 0.1}, {"x": 0.9, "y": 0.1}, {"x": 0.9, "y": 0.9}]
    base = {"name": " Toddlers ", "cameraId": "cam-a", "polygon": poly, "places": 12,
            "targetRatio": 6, "watched": {"mode": "working"}, "alertAfterSeconds": 30,
            "notifyInApp": True, "notifyEmail": False}
    r = admin.post("/rooms", json=base); print("POST working", r.status_code, r.text[:200])
    rid = r.json()["id"]
    cust = dict(base, watched={"mode": "custom", "from": "07:30", "to": "16:00"})
    r = admin.patch(f"/rooms/{rid}", json=cust); print("PATCH custom", r.status_code, r.text[:200])
    r = admin.patch(f"/rooms/{rid}", json=dict(base, watched={"mode": "working", "from": None, "to": None})); print("PATCH working null", r.status_code)
    r = admin.post(f"/rooms/{rid}/pause", json={"reason": "holiday"}); print("pause", r.status_code, r.json().get("state"), r.json().get("whyNot"))
    r = admin.post(f"/rooms/{rid}/resume"); print("resume", r.status_code)
    r = admin.post(f"/rooms/{rid}/resume", json=None); print("resume null", r.status_code)
    r = admin.post(f"/rooms/{rid}/ruler/mark"); print("mark (no body)", r.status_code, r.text[:150])
    marks = [{"footY": 0.4, "height": 0.2, "cm": 100}, {"footY": 0.8, "height": 0.4, "cm": 100}]
    r = admin.post(f"/rooms/{rid}/ruler", json={"marks": marks}); print("ruler", r.status_code, r.text[:200])
    r = admin.post(f"/rooms/{rid}/ruler", json={"marks": []}); print("ruler clear", r.status_code)
    r = admin.post(f"/rooms/{rid}/count", json={"children": 7}); print("count admin", r.status_code)
    r = teacher.post(f"/rooms/{rid}/count", json={"children": 9}); print("count teacher", r.status_code, r.text[:150])
    r = teacher.post(f"/rooms/{rid}/count/", json={"children": 9}); print("count teacher slash", r.status_code)
    r = teacher.post("/rooms", json=base); print("TEACHER POST /rooms", r.status_code, r.text[:150])
    r = teacher.patch(f"/rooms/{rid}", json=base); print("TEACHER PATCH", r.status_code)
    r = teacher.delete(f"/rooms/{rid}"); print("TEACHER DELETE", r.status_code)
    r = teacher.post(f"/rooms/{rid}/pause", json={"reason": "x"}); print("TEACHER pause", r.status_code)
    for p in ("/rooms", "/rooms/summary", f"/rooms/{rid}", f"/rooms/{rid}/history?days=7", f"/cameras/wall", "/attention", "/system/health", "/system/capabilities"):
        print("TEACHER GET", p, teacher.get(p).status_code)
    r = admin.get("/cameras/wall"); print("WALL", r.status_code, json.dumps(r.json())[:1500])
    w = r.json()
    for cam in w.get("cameras", []):
        for rd in cam.get("readings", []):
            if rd["feature"] == "rooms": print("wall rooms reading", rd)
    r = admin.delete(f"/rooms/{rid}"); print("DELETE", r.status_code, repr(r.text))
    r = admin.get(f"/rooms/{rid}/timeline"); print("timeline nodate", r.status_code)
    r = admin.post("/rooms", json=dict(base, polygon=[{"x": 0.1, "y": 0.1}, {"x": 2, "y": 0.1}, {"x": 0.9, "y": 0.9}])); print("bad poly", r.status_code, r.text[:200])
    r = admin.post(f"/rooms", json=dict(base, name="")); print("empty name", r.status_code, r.text[:200])
    r = admin.post("/rooms", json=dict(base, extra=1)); print("extra field", r.status_code)


def test_probe_cam(admin, teacher, parts):
    r = admin.patch("/cameras/cam-a", json={"features": ["counting", "rooms"]}); print("PATCH cam features", r.status_code, r.text[:200])
    r = admin.get("/cameras"); print("cameras", r.status_code, [c.get("features") for c in r.json()][:2])
    for q in ("feature=rooms&colour=1", "feature=rooms&colour=person", "feature=rooms"):
        r = admin.get(f"/cameras/cam-a/detections?{q}"); print("det", q, r.status_code)
    r = teacher.get("/cameras/cam-a/detections?feature=rooms"); print("teacher det", r.status_code)
    r = admin.get("/settings/alerts"); print(json.dumps(r.json())[:900])
    r = teacher.get("/settings/alerts"); print("teacher alerts", r.status_code)
    r = admin.get("/rooms/nope"); print("404", r.status_code, r.text)
    r = admin.post("/rooms/nope/count", json={"children": 1}); print("404 count", r.status_code)
    r = admin.post("/rooms", json={"name": "x", "cameraId": "cam-zzz", "polygon": [{"x":0.1,"y":0.1},{"x":0.9,"y":0.1},{"x":0.9,"y":0.9}], "watched": {"mode": "working"}}); print("unknown cam", r.status_code, r.text[:200])


def test_probe_teacher(teacher, admin):
    for p in ("/settings/school", "/breaches", "/zones", "/cameras", "/cameras/wall", "/cameras/cam-a/detections?feature=rooms", "/system/capabilities", "/attention", "/licence"):
        print("TEACHER GET", p, teacher.get(p).status_code)
    r = teacher.post("/cameras/cam-a/recording"); print("teacher rec", r.status_code, r.text[:100])


def test_probe_rules(admin):
    for k in ("roomAlone", "roomUnconfirmed", "roomRatio"):
        for body in ({"inApp": False}, {"email": True}, {"push": True}):
            r = admin.patch(f"/settings/alerts/rules/{k}", json=body); print("RULE", k, body, r.status_code, r.text[:160])


def test_probe_bare(user_store, authed, bare_live_store):
    app_module.set_store(bare_live_store)
    application = app_module.create_app(); application.state.users = user_store
    c = authed(application, role="admin")
    for p in ("/rooms", "/rooms/summary", "/rooms/x", "/rooms/x/history", "/rooms/x/timeline?date=2026-12-15", "/cameras/wall", "/system/health"):
        r = c.get(p); print("BARE GET", p, r.status_code, r.text[:140])
    r = c.post("/rooms", json=body()); print("BARE POST", r.status_code, r.text[:140])
    r = c.post("/rooms/x/count", json={"children": 1}); print("BARE count", r.status_code, r.text[:140])
    app_module.set_store(MockStore())
    application = app_module.create_app(); application.state.users = user_store
    c = TestClient(application, headers={"Authorization": c.headers["Authorization"]})   # same user store: sign in once
    for p in ("/rooms", "/rooms/summary"):
        r = c.get(p); print("MOCK GET", p, r.status_code, r.text[:200])
