"""Wire probe, slice 3 (audit round 1): real engine JSON vs the keys wire.ts reads.

Run:  cd E:/VG-nursery/engine && python -m pytest ../specs/038-nursery-console/notes/wire_probe_pickup.py -s -p no:cacheprovider
Uses the fixtures of tests/test_pickup_api.py. Bodies are built exactly as api.ts builds them.
"""
from __future__ import annotations
import json, re, sys
from datetime import date, timedelta
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[3] / "engine"
sys.path.insert(0, str(ENGINE)); sys.path.insert(0, str(ENGINE / "tests"))
from conftest import *  # noqa
from test_pickup_api import parts, app, admin, teacher, seed, decision, today, unit  # noqa

WIRE = Path(__file__).resolve().parents[3] / "web/src/services/wire.ts"


def ts_fields(name):
    src = WIRE.read_text(encoding="utf-8")
    m = re.search(r"export interface %s(?: extends \w+)?\s*\{(.*?)\n\}" % name, src, re.S)
    body = re.sub(r"/\*.*?\*/", "", m.group(1), flags=re.S)
    return set(re.findall(r"^\s*(\w+)\??:", body, re.M))


def check(label, obj, tsname):
    got, want = set(obj), ts_fields(tsname)
    print(f"{label:22} engine-only={sorted(got - want)} ts-only={sorted(want - got)}")


def test_probe(admin, teacher, parts):
    t = today(parts)
    soon = (date.fromisoformat(t) + timedelta(days=5)).isoformat()
    # bodies as api.ts builds them
    r = admin.patch("/people/mum/profile", json={"family": "Salem", "relation": "mother", "phones": ["0100"]}); print("PATCH adult", r.status_code, r.text[:200])
    check("PersonProfile", r.json(), "PersonProfile")
    r = admin.patch("/people/adam/profile", json={"family": "Salem", "roomId": None}); print("PATCH child", r.status_code, r.text[:200])
    r = admin.patch("/people/adam/profile", json={"family": None}); print("PATCH child null family", r.status_code)
    r = admin.put("/people/mum/children/adam", json={"validUntil": soon}); print("PUT link", r.status_code, r.text[:200])
    r = admin.put("/people/mum/children/jana", json={"validUntil": None}); print("PUT link null", r.status_code)
    r = admin.put("/people/driver/children/adam", json={"validUntil": "2020-01-01"}); print("PUT past", r.status_code)
    p = admin.get("/people/mum/profile").json(); check("PersonProfile(get)", p, "PersonProfile")
    check("ChildLink", p["mayCollect"][0], "ChildLink")
    c = admin.get("/people/adam/profile").json(); check("AdultLink", c["collectedBy"][0], "AdultLink")
    e = admin.get("/people/ending?days=30"); print("ending", e.status_code, e.json()); check("EndingSoon", e.json()[0], "EndingSoon")
    print("ENUM type", p["type"], c["type"])
    # directory
    d = admin.get("/people"); print("people", d.status_code, [(x["id"], x["type"]) for x in d.json()])
    check("DirectoryPerson", d.json()[0], "DirectoryPerson")
    # door
    r = admin.put("/cameras/door-1/door", json={"kind": "pickup"}); print("door", r.status_code, r.text)
    src = next(s for s in admin.get("/sources").json() if s["id"] == "door-1"); print("source doorKind", src.get("doorKind"), src["features"])
    r = admin.get("/cameras"); print("cameras", r.status_code, [(c.get("id"), c.get("doorKind"), c.get("features")) for c in r.json()][:2])
    # pickup rows
    seed(parts)
    row = seed(parts, result="notSure", reason="unknownFace", sure=False, adult_id=None, adult_name=None,
               relation=None, family=None, picture=b"\xff\xd8x")
    row2 = seed(parts, result="notAuthorised", reason="permissionEnded", reason_date=date(2026, 1, 1))
    for q in ({"date": t}, {"date": t, "kind": "pickup"}, {"date": t, "kind": "pickup", "q": "adam"}):
        r = admin.get("/pickups", params=q); print("GET /pickups", q, r.status_code, len(r.json()))
    rows = admin.get("/pickups", params={"date": t}).json()
    check("PickupRow", rows[0], "PickupRow")
    s = admin.get("/pickups/summary", params={"date": t}); print("summary", s.json()); check("PickupSummary", s.json(), "PickupSummary")
    print("summary nodate", admin.get("/pickups/summary").status_code)
    r = admin.get(f"/pickups/{row.id}/picture"); print("picture", r.status_code, r.headers.get("content-type"), r.headers.get("cache-control"))
    r = admin.get(f"/pickups/{row2.id}/picture"); print("picture none", r.status_code, r.text[:100])
    r = admin.post(f"/pickups/{row.id}/check"); print("check admin", r.status_code); check("PickupRow(check)", r.json(), "PickupRow")
    r = admin.post(f"/pickups/{row.id}/check"); print("check again", r.status_code, r.text[:100])
    r = teacher.post(f"/pickups/{row2.id}/check"); print("check teacher", r.status_code)
    r = admin.get("/pickups/export", params={"date": t}); print("export", r.status_code, r.headers.get("content-disposition"))
    # teacher
    print("TEACHER list today", teacher.get("/pickups", params={"date": t}).status_code)
    r = teacher.get("/pickups", params={"date": "2026-01-05"}); print("TEACHER other day", r.status_code, r.text)
    print("TEACHER summary", teacher.get("/pickups/summary").status_code)
    print("TEACHER export", teacher.get("/pickups/export", params={"date": t}).status_code)
    print("TEACHER picture", teacher.get(f"/pickups/{row.id}/picture").status_code)
    print("TEACHER people/ending", teacher.get("/people/ending").status_code)
    print("TEACHER profile", teacher.get("/people/mum/profile").status_code)
    print("TEACHER door", teacher.put("/cameras/door-1/door", json={"kind": "arrival"}).status_code)
    print("TEACHER people", teacher.get("/people").status_code)
    # settings
    sc = admin.get("/settings/school").json()
    print("SETTINGS keys", {k: v for k, v in sc.items() if "indow" in k or "icture" in k or k.startswith(("arrival", "pickup"))})
    check("SchoolProfile", sc, "SchoolProfile")
    for body in ({"arrivalFrom": "07:00", "arrivalTo": "08:30"}, {"pickupFrom": "13:00", "pickupTo": "16:00"},
                 {"arrivalWindow": {"from": "07:00", "to": "08:30"}}, {"unknownPictureDays": 14}):
        r = admin.patch("/settings/site", json=body); print("PATCH site", body, r.status_code, r.text[:200])
    print("TEACHER school", teacher.get("/settings/school").status_code, "alerts", teacher.get("/settings/alerts").status_code, "sources", teacher.get("/sources").status_code, "cameras", teacher.get("/cameras").status_code, "rooms", teacher.get("/rooms").status_code)
    # alert rules / attention / health
    print("alerts", json.dumps(admin.get("/settings/alerts").json())[:700])
    att = [i for i in admin.get("/attention").json() if i["kind"] == "pickup"]; print("ATTENTION", json.dumps(att, indent=1)[:900])
    for i in att: check("AttentionItem", i, "AttentionItem")
    hl = admin.get("/system/health").json(); print("HEALTH", [(p["key"], p["detail"], p["severity"]) for p in hl["pipeline"] if "ickup" in p["key"]])
    w = admin.get("/cameras/wall"); print("wall", w.status_code)
    for cam in w.json().get("cameras", []):
        for rd in cam.get("readings", []): print("wall reading", rd)
    print("det", admin.get("/cameras/door-1/detections?feature=pickup").status_code)
    # enrolment body as api.ts builds it
    r = admin.post("/enrolment/sessions", json={"name": "N", "type": "Child", "group": None, "detail": None, "personId": None,
                                               "profile": {"family": None, "roomId": None}}); print("ENROL child (no service)", r.status_code, r.text[:160])
    r = admin.post("/enrolment/sessions", json={"name": "N", "type": "Adult", "group": "", "detail": "", "personId": None,
        "profile": {"family": None, "relation": None, "phones": [], "children": [{"childId": "adam", "validUntil": None}]}}); print("ENROL adult", r.status_code, r.text[:160])
    # removal
    r = admin.delete("/people/adam"); print("DELETE child", r.status_code)
    rows = admin.get("/pickups", params={"date": t}).json(); print("after removal", [(x["childName"], x["childRemoved"], x["childId"]) for x in rows])


def test_probe_round3(admin, teacher, parts, app, tmp_path):
    from types import SimpleNamespace
    from vg.identity.enrolment import EnrolmentService, StagedPhoto
    from vg.settings_store import SiteSettingsStore
    site = SiteSettingsStore(tmp_path / "site.db")
    parts.store.site_settings = site
    try:
        for body in ({"arrivalWindow": {"from": "07:00", "to": "08:30"}},
                     {"pickupWindow": {"from": "13:30", "to": "16:00"}},
                     {"unknownPictureDays": 14},
                     {"arrivalWindow": {"from": "09:00", "to": "08:00"}}):
            r = admin.patch("/settings/site", json=body)
            print("R3 PATCH", body, r.status_code, {k: v for k, v in r.json().items() if "indow" in k or "icture" in k} if r.status_code == 200 else r.text[:150])
        sc = admin.get("/settings/school").json()
        print("R3 school", sc["arrivalWindow"], sc["pickupWindow"], sc["unknownPictureDays"])
        print("R3 teacher school", {k: teacher.get("/settings/school").json().get(k) for k in ("arrivalWindow", "pickupWindow")})
        # enrolment as Enrol.tsx / api.ts build it
        service = EnrolmentService(parts.gallery, SimpleNamespace(model_name="sface-2021dec"))
        app.state.enrolment = service
        for body in ({"name": "Kid K", "type": "Child", "group": None, "detail": None, "personId": None,
                      "profile": {"family": None, "roomId": None}},
                     {"name": "Aunt A", "type": "Adult", "group": None, "detail": None, "personId": None,
                      "profile": {"family": "Salem", "relation": None, "phones": ["0100", "0111"],
                                  "children": [{"childId": "adam", "validUntil": None}, {"childId": "jana", "validUntil": "2027-01-01"}]}}):
            r = admin.post("/enrolment/sessions", json=body); print("R3 ENROL", r.status_code, sorted(r.json()) if r.status_code == 201 else r.text[:150])
            if r.status_code != 201: continue
            sid = r.json()["id"]
            for i in range(5):
                service.session(sid).photos.append(StagedPhoto(id=f"p{i}", usable=True, score=90.0, face_pixels=120, confidence=0.9, similarity=0.1, yaw=0.0, note="x", vector=unit(900 + i + len(body["name"]))))
            c = admin.post(f"/enrolment/sessions/{sid}/commit"); print("R3 COMMIT", c.status_code, c.json() if c.status_code == 200 else c.text[:200])
            if c.status_code == 200: check("DirectoryPerson(commit)", c.json(), "DirectoryPerson")
        ids = {p["name"]: p["id"] for p in admin.get("/people").json()}
        print("R3 ids", ids)
        for n, i in ids.items():
            if n in ("Kid K", "Aunt A"):
                p = admin.get(f"/people/{i}/profile").json(); print("R3 PROFILE", n, p["type"], p["family"], p["relation"], p["phones"], p["mayCollect"], p["collectedBy"])
        print("R3 ending", admin.get("/people/ending?days=400").json())
        # teacher check on a row of another day / non-existing
        print("R3 check missing", admin.post("/pickups/nope/check").status_code, admin.get("/pickups/nope/picture").status_code)
        # attendance excludes kids?
        print("R3 attendance status", admin.get("/attendance").status_code)
    finally:
        parts.store.site_settings = None
        site.close_db()
