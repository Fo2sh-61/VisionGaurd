import sys
from pathlib import Path
ENGINE = Path(__file__).resolve().parents[3] / "engine"
sys.path.insert(0, str(ENGINE)); sys.path.insert(0, str(ENGINE / "tests"))
from conftest import *  # noqa
from test_insights_api import (app, admin, teacher, parts, week, get, TUE, WED, THU, SAT, MON, watch, seen, decision, audit)  # noqa

def test_s(admin, teacher, week):
    for who, c in (("admin", admin), ("teacher", teacher)):
        for path, q in (("/rooms", {}), ("/pickups", {}), ("/incidents", {}), ("/incidents", {"from": "2026-12-09", "to": "2026-12-16"})):
            r = c.get(path, params=q)
            print("SEARCH", who, path, q, r.status_code, (str(r.json())[:120] if r.status_code == 200 else r.text[:80]))
