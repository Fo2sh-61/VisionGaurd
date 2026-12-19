"""Compare kid/adult models on the daycare dataset. Prints a table, writes scores.json.

Per model, on every labelled person (no reading = counted as "not sure"):
  separation   chance that a random kid looks more child-like to the model than a
               random adult (50 % = coin toss, 100 % = perfect); no line needed
  at the middle line (p_child 0.5; MiVOLO: 16.5 y, halfway between 10 and 23):
               kids called child / adults called adult
  with a "not sure" band (p_child 0.4-0.6; MiVOLO: child under 12, adult 23+)
Usage: python score.py <daycare_eval folder>
"""
import csv
import json
import sys
from pathlib import Path

import numpy as np

D = Path(sys.argv[1])


def separation(kid_scores, adult_scores):
    """Mann-Whitney AUC: P(kid score > adult score), ties count half."""
    k, a = np.asarray(kid_scores, float), np.asarray(adult_scores, float)
    allv = np.concatenate([k, a])
    order = allv.argsort(kind="mergesort")
    ranks = np.empty(len(allv))
    sv = allv[order]
    i = 0
    while i < len(sv):
        j = i
        while j + 1 < len(sv) and sv[j + 1] == sv[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2 + 1
        i = j + 1
    rk = ranks[:len(k)].sum()
    return (rk - len(k) * (len(k) + 1) / 2) / (len(k) * len(a))


def load_mivolo():
    rows = [r for r in csv.DictReader(open(D / "mivolo" / "readings.csv", encoding="utf-8"))
            if r["version"] == "widescreen"]
    out = []
    for r in rows:
        age = float(r["age"]) if r["age"] else None
        # child-likeness: younger = more child-like; no reading = middle (counted not sure)
        score = None if age is None else -age
        call_mid = None if age is None else ("child" if age < 16.5 else "adult")
        call_band = None if age is None else ("child" if age < 12 else "adult" if age >= 23 else None)
        out.append((r["labelled_as"], score, call_mid, call_band, int(r["box_h"])))
    return out


def load_crops(name):
    out = []
    for r in csv.DictReader(open(D / f"{name}.csv", encoding="utf-8")):
        p = float(r["p_child"])
        call_mid = "child" if p >= 0.5 else "adult"
        call_band = "child" if p > 0.6 else "adult" if p < 0.4 else None
        out.append((r["labelled_as"], p, call_mid, call_band, int(r["box_h"])))
    return out


def load_detector(name):
    """A detector finds people itself; a labelled person it did not find = no reading."""
    out = []
    for r in csv.DictReader(open(D / f"{name}.csv", encoding="utf-8")):
        if r["found"] != "1":
            out.append((r["labelled_as"], None, None, None, int(r["box_h"])))
            continue
        p = float(r["p_child"])
        call = r["called"]
        out.append((r["labelled_as"], p, call, call, int(r["box_h"])))
    return out


def report(name, rows):
    res = {}
    kids = [r for r in rows if r[0] == "child"]
    adults = [r for r in rows if r[0] == "adult"]
    ks = [r[1] for r in kids if r[1] is not None]
    as_ = [r[1] for r in adults if r[1] is not None]
    res["separation"] = 100 * separation(ks, as_)
    res["no_reading_kids"] = 100 * sum(r[1] is None for r in kids) / len(kids)
    res["no_reading_adults"] = 100 * sum(r[1] is None for r in adults) / len(adults)
    res["mid_kids_child"] = 100 * sum(r[2] == "child" for r in kids) / len(kids)
    res["mid_adults_adult"] = 100 * sum(r[2] == "adult" for r in adults) / len(adults)
    res["band_kids_child"] = 100 * sum(r[3] == "child" for r in kids) / len(kids)
    res["band_kids_adult"] = 100 * sum(r[3] == "adult" for r in kids) / len(kids)
    res["band_adults_adult"] = 100 * sum(r[3] == "adult" for r in adults) / len(adults)
    res["band_adults_child"] = 100 * sum(r[3] == "child" for r in adults) / len(adults)
    big = [r for r in rows if r[4] >= 150 and r[1] is not None]
    res["separation_big"] = 100 * separation([r[1] for r in big if r[0] == "child"],
                                             [r[1] for r in big if r[0] == "adult"])
    res["n_kids"], res["n_adults"] = len(kids), len(adults)
    print(f"{name:10} separation {res['separation']:5.1f} % (people 150+ px tall: {res['separation_big']:5.1f} %) | "
          f"middle line: kids right {res['mid_kids_child']:5.1f} %, adults right {res['mid_adults_adult']:5.1f} % | "
          f"with not-sure band: kids child/ADULT {res['band_kids_child']:4.1f}/{res['band_kids_adult']:4.1f} %, "
          f"adults adult/CHILD {res['band_adults_adult']:4.1f}/{res['band_adults_child']:4.1f} % | "
          f"no reading kids {res['no_reading_kids']:.0f} %")
    return res


scores = {}
if (D / "mivolo" / "readings.csv").exists():
    scores["mivolo"] = report("mivolo", load_mivolo())
for name in ("awiros", "siglip2", "taught", "probe_newsite", "probe_newcam", "probe_samecam"):
    if (D / f"{name}.csv").exists():
        scores[name] = report(name, load_crops(name))
for name in ("room110",):
    if (D / f"{name}.csv").exists():
        scores[name] = report(name, load_detector(name))
(D / "scores.json").write_text(json.dumps(scores, indent=1))
