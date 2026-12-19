"""Summarise out/readings.csv from run_eval.py. Prints plain tables, writes out/summary.json."""
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

OUT = Path(sys.argv[1])
rows = list(csv.DictReader(open(OUT / "readings.csv", encoding="utf-8")))
UNSURE = 2
summary = {}

for version in ("as_is", "widescreen"):
    R = [r for r in rows if r["version"] == version]
    if not R:
        continue
    s = {}
    print(f"\n===== {version}: {len(R)} labelled people, "
          f"{len({r['picture'] for r in R})} pictures")
    for c in ("child", "adult"):
        C = [r for r in R if r["labelled_as"] == c]
        read = [float(r["age"]) for r in C if r["age"]]
        found = sum(int(r["finder_found"]) for r in C)
        why = Counter(r["no_reading_because"] for r in C if not r["age"])
        used = Counter(r["used"] for r in C if r["age"])
        pct = np.percentile(read, [10, 25, 50, 75, 90]).round(1).tolist() if read else []
        print(f"{c}: {len(C)} labelled | person finder found {found} ({100 * found / len(C):.0f} %) | "
              f"got an age {len(read)} ({100 * len(read) / len(C):.0f} %)")
        print(f"   ages read, 10/25/50/75/90 %: {pct}")
        print(f"   read from: {dict(used)}")
        print(f"   no reading: {dict(why)}")
        hist = np.histogram(read, bins=np.arange(0, 62, 2))[0].tolist()
        s[c] = {"labelled": len(C), "finder_found": found, "read": len(read), "pct": pct,
                "used": dict(used), "why_none": dict(why), "hist2y": hist}

    print("\nline | kids: child / not sure / ADULT (wrong) | adults: adult / not sure / CHILD (wrong)"
          " | plain line, no 'not sure': kids wrong, adults wrong, all right")
    lines = {}
    for cut in range(8, 21):
        out = {}
        for c in ("child", "adult"):
            a = np.array([float(r["age"]) for r in R if r["labelled_as"] == c and r["age"]])
            n = max(len(a), 1)
            child, adult = (a < cut - UNSURE).sum(), (a >= cut + UNSURE).sum()
            out[c] = {"child": 100 * child / n, "unsure": 100 * (len(a) - child - adult) / n,
                      "adult": 100 * adult / n, "below_line": 100 * (a < cut).sum() / n}
        kid_wrong = 100 - out["child"]["below_line"]
        adult_wrong = out["adult"]["below_line"]
        nk = s["child"]["read"]
        na = s["adult"]["read"]
        right = (out["child"]["below_line"] * nk + (100 - adult_wrong) * na) / max(nk + na, 1)
        lines[cut] = {**out, "kid_wrong": kid_wrong, "adult_wrong": adult_wrong, "right": right}
        print(f"{cut:>4} | {out['child']['child']:5.1f} / {out['child']['unsure']:5.1f} / {out['child']['adult']:5.1f} "
              f"| {out['adult']['adult']:5.1f} / {out['adult']['unsure']:5.1f} / {out['adult']['child']:5.1f} "
              f"| {kid_wrong:5.1f} {adult_wrong:5.1f} {right:5.1f}")
    s["lines"] = lines

    print("\nby what it read from (line 14, plain): kids wrong % / adults wrong % (count)")
    for u in ("face + body", "body only", "face only"):
        for c in ("child", "adult"):
            a = np.array([float(r["age"]) for r in R if r["labelled_as"] == c and r["used"] == u and r["age"]])
            if len(a):
                wrong = (a >= 14).mean() if c == "child" else (a < 14).mean()
                print(f"   {u:12} {c}: {100 * wrong:5.1f} % wrong  (n={len(a)})")

    print("\nby box height (line 14, plain): kids wrong % / adults wrong %")
    by = defaultdict(lambda: defaultdict(list))
    for r in R:
        if r["age"]:
            h = int(r["box_h"])
            b = "<80" if h < 80 else "80-150" if h < 150 else "150-250" if h < 250 else "250+"
            by[b][r["labelled_as"]].append(float(r["age"]))
    for b in ("<80", "80-150", "150-250", "250+"):
        k, a = np.array(by[b]["child"]), np.array(by[b]["adult"])
        kw = f"{100 * (k >= 14).mean():5.1f} % (n={len(k)})" if len(k) else "-"
        aw = f"{100 * (a < 14).mean():5.1f} % (n={len(a)})" if len(a) else "-"
        print(f"   {b:>8} px: kids {kw} | adults {aw}")
    summary[version] = s

(OUT / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
