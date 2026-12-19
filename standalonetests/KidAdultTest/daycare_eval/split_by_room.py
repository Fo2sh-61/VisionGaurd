"""Score the Project3 results separately for clips that clearly repeat a teaching camera
and clips that look least like any teaching picture.
Usage: python -P split_by_room.py <final_test_project3 folder>
"""
import csv
import sys
from pathlib import Path

D = Path(sys.argv[1])


def separation(k, a):
    """Chance a random kid scores more child-like than a random adult (ties half)."""
    return sum((x > y) + 0.5 * (x == y) for x in k for y in a) / (len(k) * len(a))


like = {r["clip"]: float(r["likeness"]) for r in csv.DictReader(open(D / "clip_rooms.csv", encoding="utf-8"))}
bands = [("same camera (0.95+)", 0.95, 2.0), ("maybe another camera (0.92-0.95)", 0.92, 0.95),
         ("least alike (under 0.92)", 0.0, 0.92)]
for name in ("taught", "siglip2"):
    rows = list(csv.DictReader(open(D / f"{name}.csv", encoding="utf-8")))
    for label, lo, hi in bands:
        sel = [r for r in rows if lo <= like[r["picture"].split("__")[1]] < hi]
        k = [float(r["p_child"]) for r in sel if r["labelled_as"] == "child"]
        a = [float(r["p_child"]) for r in sel if r["labelled_as"] == "adult"]
        clips = sorted({r["picture"].split("__")[1] for r in sel}, key=int)
        kr = 100 * sum(p >= 0.5 for p in k) / len(k)
        ar = 100 * sum(p < 0.5 for p in a) / len(a)
        print(f"{name:8} {label:34} clips {len(clips):2d}  kids {len(k):5d}  adults {len(a):4d}  "
              f"separation {100 * separation(k, a):5.1f} %  kids right {kr:5.1f} %  adults right {ar:5.1f} %")
