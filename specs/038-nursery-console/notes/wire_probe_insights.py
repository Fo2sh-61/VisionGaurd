"""Wire probe, slice 5 (audit round 1): real engine JSON vs the keys wire.ts reads, recursively.

Run:  cd E:/VG-nursery/engine && python -m pytest ../specs/038-nursery-console/notes/wire_probe_insights.py -s -p no:cacheprovider
"""
from __future__ import annotations
import json, re, sys
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[3] / "engine"
sys.path.insert(0, str(ENGINE)); sys.path.insert(0, str(ENGINE / "tests"))
from conftest import *  # noqa
import pytest
from test_insights_api import (app, admin, teacher, parts, week, get, TUE, WED, THU, SAT, MON,  # noqa
                               watch, seen, decision, audit)

SRC = (Path(__file__).resolve().parents[3] / "web/src/services/wire.ts").read_text(encoding="utf-8")
PROBLEMS = []
INSTANCES = {}


def ts_fields(name):
    m = re.search(r"export interface %s(?: extends ([\w, ]+))?\s*\{(.*?)\n\}" % name, SRC, re.S)
    if not m:
        return None
    body = re.sub(r"/\*.*?\*/", "", m.group(2), flags=re.S)
    f = set(re.findall(r"^\s*(\w+)\??:", body, re.M))
    for p in (m.group(1) or "").split(","):
        if p.strip():
            f |= ts_fields(p.strip()) or set()
    return f


def walk(path, obj, tsname, acc):
    """acc: path -> (tsname, set of keys seen across all instances)."""
    if isinstance(obj, dict):
        e = acc.setdefault(path, [tsname, set()])
        e[1] |= set(obj)


# path template -> TS type (lists use [] in path)
BLOCKS = {
 "supervision": "SupervisionBlock", "supervision.overall": "Measure", "supervision.vsBefore": "Usual",
 "supervision.rooms[]": "RoomInsight", "supervision.comment": "Comment",
 "heat": "HeatBlock", "heat.rows[]": "HeatRow", "heat.totalAlone": "Measure", "heat.comment": "Comment",
 "ratio": "RatioBlock", "ratio.comment": "Comment",
 "occupancy": "OccupancyBlock", "occupancy.comment": "Comment",
 "alerts": "AlertsBlock", "alerts.byDay[]": "AlertDay", "alerts.response": "InsightsResponse",
 "alerts.comment": "Comment", "alerts.responseComment": "Comment",
 "staff": "StaffBlock", "staff.onTime[]": "Measure", "staff.overall": "Measure", "staff.vsBefore": "Usual",
 "staff.lateStaff[]": "LateStaff", "staff.comment": "Comment",
 "pickups": "PickupsBlock", "pickups.total": "Measure", "pickups.late": "Measure",
 "pickups.wrongAdult": "Measure", "pickups.comment": "Comment",
 "live": "LiveStrip", "live.rooms[]": "LiveRoom",
 "targets": "Targets",
 "measures[]": "ReportMeasure", "measures[].value": "Measure", "measures[].usual": "Usual",
 "measures[].target": "Target", "measures[].sub": "Comment", "measures[].before": "Measure",
}
REPORT = {
 "": "ReportBase", "targets": "Targets", "measures[]": "ReportMeasure", "measures[].value": "Measure",
 "measures[].usual": "Usual", "measures[].target": "Target", "measures[].sub": "Comment",
 "measures[].before": "Measure", "summary[]": "Comment", "rooms[]": "RoomInsight", "roomsState": "Block",
 "heat": "HeatBlock", "heat.rows[]": "HeatRow", "heat.totalAlone": "Measure", "heat.comment": "Comment",
 "children": "ChildrenSection", "children.byRoom[]": "ChildRoomRow", "children.absentList[]": "ChildRef",
 "children.mostAbsent[]": "MostAbsent", "children.occupancy": "OccupancyBlock", "children.occupancy.comment": "Comment",
 "pickups": "PickupsSection", "pickups.wrongAdult": "Measure", "pickups.late": "Measure",
 "pickups.byRelation[]": "RelationCount", "pickups.exceptions[]": "PickupException", "pickups.lateList[]": "PickupException",
 "staff": "StaffSection", "staff.rows[]": "StaffRow", "staff.weekRows[]": "StaffWeekRow", "staff.weekRows[].cells[]": "StaffCell",
 "danger": "DangerSection", "danger.areas[]": "DangerArea",
 "events": "EventsSection", "events.items[]": "ReportEvent",
 "followUps[]": "FollowUp", "followUps[].action": "Comment", "followUps[].why": "Comment",
 "timelines[]": "RoomTimeline", "timelines[].segments[]": "RoomSegment",
 "targetsMet": "TargetsMet", "dayRows[]": "DayRow", "weekRow": "DayRow",
 "wentWell[]": "Comment", "needsAttention[]": "Comment",
}


NULLS = {}
def ts_decl(name):
    m = re.search(r"export interface %s(?: extends ([\w, ]+))?\s*\{(.*?)\n\}" % name, SRC, re.S)
    if not m: return {}
    d = {}
    for line in re.findall(r"^\s*(\w+)(\??):\s*([^;\n]*)", re.sub(r"/\*.*?\*/", "", m.group(2), flags=re.S), re.M):
        d[line[0]] = (line[1], line[2])
    for q in (m.group(1) or "").split(","):
        if q.strip(): d = {**ts_decl(q.strip()), **d}
    return d

def collect(obj, path, acc):
    if isinstance(obj, dict):
        acc.setdefault(path, set()).update(obj); INSTANCES.setdefault(path, []).append(obj)
        for k, v in obj.items():
            collect(v, f"{path}.{k}" if path else k, acc)
    elif isinstance(obj, list):
        for v in obj:
            collect(v, path + "[]", acc)


def compare(label, doc, mapping, root):
    acc = {}; INSTANCES.clear()
    collect(doc, "", acc)
    mapping = dict(mapping); mapping.setdefault("", root)
    for path, keys in sorted(acc.items()):
        # Comment.params and byKind are free dicts
        if path.endswith(".params") or path.endswith("byKind") or path.endswith("reasonParams"):
            continue
        t = mapping.get(path)
        if t is None:
            print(f"  [{label}] unmapped path {path or '<root>'}: keys={sorted(keys)[:6]}")
            continue
        want = ts_fields(t)
        if want is None:
            print(f"  [{label}] no TS type {t}"); continue
        decl = ts_decl(t)
        for inst in INSTANCES.get(path, []):
            for k, v in inst.items():
                if v is None and k in decl and "null" not in decl[k][1] and decl[k][0] != "?":
                    msg = f"{label} {path}.{k} is null but TS says {decl[k][1]!r}"
                    if msg not in PROBLEMS: PROBLEMS.append(msg)
        eo, to = sorted(keys - want), sorted(want - keys)
        if eo or to:
            msg = f"{label} {path or '<root>'} ({t}) engine-only={eo} ts-only={to}"
            print("  DIFF", msg); PROBLEMS.append(msg)


@pytest.fixture
def full(week):
    p = week
    # more data for report sections: arrivals, a late pickup by a permission row, danger, outage, camera stop
    p.pickups.record(decision(TUE, p.seed.at(TUE, "15:30"), child_id="adam", child_name="Adam Salem",
                              reason="permissionEnded", reason_date=__import__("datetime").date(2026,12,1), result="notAuthorised", sure=True))
    p.pickups.record(decision(TUE, p.seed.at(TUE, "15:40"), child_id="lily", child_name="Lily Hassan",
                              result="notSure", sure=False, adult_id=None, adult_name=None, relation=None))
    for hhmm, lo, hi, low in (("08:10", 4, 6, 0), ("08:11", 5, 7, 1)):
        p.rooms.add_sample(p.sun.id, p.seed.at(TUE, hhmm), lo, hi, 1, bool(low))
    since = p.seed.at(TUE, "10:00")
    try:
        from vg.alerts.events import camera_item_id
        p.alerts.outage_open(camera_item_id("door-1", since), "door-1", since, since)
    except Exception as e:
        print("outage seed failed", e)
    p.rooms.change_state(p.sun.id, "cantConfirm", p.seed.at(TUE, "10:30"))
    p.rooms.change_state(p.sun.id, "withTeacher", p.seed.at(TUE, "11:00"))
    return p


def test_probe(admin, teacher, full):
    p = full
    # exactly as api.ts: period/date; from; kind/limit
    for period in ("today", "week", "month"):
        r = admin.get("/insights", params={"period": period, "date": THU}); assert r.status_code == 200, r.text
        compare("insights/" + period, r.json(), BLOCKS, "Insights")
    r = admin.get("/insights", params={"period": "week"}); print("insights no date", r.status_code)
    d = admin.get("/insights", params={"period": "today", "date": TUE}).json()
    compare("insights/today-TUE", d, BLOCKS, "Insights")
    print("measure keys", [m["key"] for m in d["measures"]], "sub", [m["sub"] for m in d["measures"]])
    print("live", d["live"]); print("occupancy", {k: v for k, v in d["occupancy"].items() if k != "building"})

    r = admin.get("/reports/daily", params={"date": TUE}); print("daily", r.status_code); D = r.json()
    compare("daily", D, {**REPORT, "": "DailyReport"}, "DailyReport")
    print("daily heat", D["heat"] is None, "sources", D["sources"], "summary", [c["key"] for c in D["summary"]])
    print("daily followUps", [(f["action"]["key"], f["why"] and f["why"]["key"]) for f in D["followUps"]])
    print("daily exceptions", [(e["child_name"] if "child_name" in e else e["childName"], e["reason"], e["result"]) for e in D["pickups"]["exceptions"]])
    r = admin.get("/reports/daily"); print("daily no date", r.status_code)
    W = admin.get("/reports/weekly", params={"from": SAT}); print("weekly SAT", W.status_code, W.text[:200] if W.status_code != 200 else "")
    if W.status_code == 200:
        W = W.json(); compare("weekly", W, {**REPORT, "": "WeeklyReport"}, "WeeklyReport")
        print("weekly summary", [c["key"] for c in W["summary"]], "well", [c["key"] for c in W["wentWell"]],
              "attn", [c["key"] for c in W["needsAttention"]], "comparedWith", W["comparedWith"], "ref", W["ref"], "final", W["final"])
        print("weekly days", W["days"], "dayRows", len(W["dayRows"]), W["weekRow"])
    r = admin.get("/reports/weekly"); print("weekly default", r.status_code, r.json().get("dateFrom") if r.status_code == 200 else r.text)
    for q in ({}, {"kind": "daily"}, {"kind": "weekly", "limit": 5}, {"limit": 60}):
        r = admin.get("/reports", params=q); print("reports", q, r.status_code)
        if r.status_code == 200:
            compare("reportlist", r.json(), {"": "ReportList", "items[]": "ReportListItem"}, "ReportList")
    print("reports items", [(i["kind"], i["dateFrom"], i["final"], i["notice"]) for i in admin.get("/reports").json()["items"]][:8])
    print("bad kind", admin.get("/reports", params={"kind": "x"}).status_code, "bad limit", admin.get("/reports", params={"limit": 61}).status_code)
    print("weekly bad from", admin.get("/reports/weekly", params={"from": MON}).status_code, admin.get("/reports/weekly", params={"from": MON}).text[:150])
    print("daily future", admin.get("/reports/daily", params={"date": "2099-01-01"}).status_code)
    print("insights bad period", admin.get("/insights", params={"period": "x"}).status_code, admin.get("/insights").status_code)

    # audit
    log = [a for a in audit(p.store) if a[0] == "report.view"]; print("AUDIT", log)

    # Teacher 403, typed addresses
    for path, q in (("/insights", {"period": "today"}), ("/reports/daily", {}), ("/reports/weekly", {}), ("/reports", {}),
                    ("/insights/", {"period": "today"}), ("/Insights", {"period": "today"}), ("/reports/daily/", {}),
                    ("//insights", {"period": "today"})):
        r = teacher.get(path, params=q); print("TEACHER", path, r.status_code)
    print("no session", __import__("fastapi.testclient", fromlist=["x"]).TestClient(admin.app).get("/insights", params={"period": "today"}).status_code)

    # Settings round trip
    from vg.settings_store import SiteSettingsStore
    ss = SiteSettingsStore(p.root / "site.db"); p.store.site_settings = ss
    s = admin.get("/settings/school"); print("settings get", s.status_code, s.json().get("dailyReportTime"), s.json().get("weeklyReportTime"))
    compare("school", s.json(), {"": "SchoolProfile"}, "SchoolProfile")
    r = admin.patch("/settings/site", json={"dailyReportTime": "17:15", "weeklyReportTime": "09:00"}); print("PATCH", r.status_code, r.json().get("dailyReportTime"), r.json().get("weeklyReportTime"))
    print("GET after", admin.get("/settings/school").json().get("dailyReportTime"), admin.get("/settings/school").json().get("weeklyReportTime"))
    print("list times", admin.get("/reports").json()["dailyTime"], admin.get("/reports").json()["weeklyTime"])
    print("PATCH bad", admin.patch("/settings/site", json={"dailyReportTime": "25:00"}).status_code, admin.patch("/settings/site", json={"weeklyReportTime": "9am"}).status_code)
    print("PATCH teacher", teacher.patch("/settings/site", json={"dailyReportTime": "10:00"}).status_code)
    print("audit settings", [a for a in audit(p.store) if "settings" in a[0]][-2:])
    print("\nPROBLEMS:", *PROBLEMS, sep="\n  ")
