"""Measure counting accuracy on photos with known counts.

  python evaluate.py                       # uses testset/truth.json
  python evaluate.py --conf 0.15 0.25 0.35 # also shows how much the threshold matters

truth.json:
  {"images": [{"file": "sacks.jpg", "truth": 30,
               "examples": [[x1,y1,x2,y2], ...],   # each is tried ALONE, then all together
               "roi": [[x,y], ...],                 # optional
               "note": "tight stack"}]}

Reliability is judged two ways, because one lucky number proves nothing:
  - error against the true count;
  - spread: does the count change when you pick a different example object?
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
from pathlib import Path

import cv2
import numpy as np

from vcount import VisualCounter, draw

HERE = Path(__file__).parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default=str(HERE / "testset" / "truth.json"))
    ap.add_argument("--weights", default=str(HERE / "models" / "yoloe-11l-seg.pt"))
    ap.add_argument("--imgsz", type=int, default=1024)
    ap.add_argument("--conf", type=float, nargs="*", default=[0.25], help="fixed thresholds")
    ap.add_argument("--rel", type=float, nargs="*", default=[0.5],
                    help="thresholds as a fraction of the example's own score")
    ap.add_argument("--iou", type=float, default=0.5)
    ap.add_argument("--backend", choices=["yoloe", "countgd"], default="yoloe",
                    help="countgd must run with countgd_env\\Scripts\\python.exe")
    a = ap.parse_args()

    spec = json.loads(Path(a.set).read_text(encoding="utf-8"))
    base = Path(a.set).parent
    outdir = HERE / "results" / ("eval" if a.backend == "yoloe" else "eval_countgd")
    outdir.mkdir(parents=True, exist_ok=True)
    if a.backend == "countgd":
        from countgd_backend import CountGDCounter
        counter = CountGDCounter()
        print(f"CountGD loaded; weights missing from checkpoint: {len(counter.missing_keys)}")
        a.rel = []  # not implemented for CountGD
    else:
        counter = VisualCounter(a.weights, imgsz=a.imgsz)

    modes = [(f"fixed {c}", {"conf": c}) for c in a.conf] + [(f"rel {r}", {"rel": r}) for r in a.rel]
    rows = []
    for n, item in enumerate(spec["images"], 1):
        test = f"t{n}_{Path(item['file']).stem}"
        img = cv2.imread(str(base / item["file"]))
        if img is None:
            print(f"SKIP {item['file']}: cannot read")
            continue
        truth = item["truth"]
        roi = np.array(item["roi"], np.float32) if item.get("roi") else None
        exs = [tuple(e) for e in item["examples"]]
        trials = [(f"ex{i + 1}", [e]) for i, e in enumerate(exs)]
        if len(exs) > 1:
            trials.append(("all", exs))
        for name, boxes in trials:
            counter.set_reference(img, boxes, [tuple(b) for b in item.get("negatives", [])])
            ref = counter.ref_score
            for mode, kw in modes:
                r = counter.count(img, iou=a.iou, roi=roi, **kw)
                err = r.count - truth
                rows.append({"test": test, "file": item["file"], "note": item.get("note", ""), "examples": name,
                             "mode": mode, "threshold": r.extra["threshold"],
                             "example_score": round(ref, 3) if ref else None,
                             "truth": truth, "count": r.count, "error": err,
                             "accuracy": round(max(0.0, 1 - abs(err) / truth), 3),
                             "ms": round(r.inference_ms, 1)})
                print(f"{test:24s} {name:4s} {mode:10s} thr {r.extra['threshold']:.3f}  count {r.count:4d}  "
                      f"truth {truth:4d}  error {err:+4d}  {r.inference_ms:5.0f} ms")
                tag = f"{test}_{name}_{mode.replace(' ', '')}"
                cv2.imwrite(str(outdir / f"{tag}.jpg"), draw(img, r, boxes, roi=roi, truth=truth))

    if not rows:
        raise SystemExit("Nothing evaluated")
    with open(outdir / "results.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    print("\nSummary per threshold (single example only, the real use case):")
    summary = {}
    for mode, _ in modes:
        single = [r for r in rows if r["mode"] == mode and r["examples"] != "all"]
        allr = [r for r in rows if r["mode"] == mode and r["examples"] == "all"]
        tests = sorted({r["test"] for r in single})
        spreads = [max(r["count"] for r in single if r["test"] == t) -
                   min(r["count"] for r in single if r["test"] == t) for t in tests]
        s = {
            "runs": len(single),
            "mean_abs_error": round(statistics.mean(abs(r["error"]) for r in single), 2),
            "mean_accuracy": round(statistics.mean(r["accuracy"] for r in single), 3),
            "worst_accuracy": min(r["accuracy"] for r in single),
            "runs_within_5pct": sum(abs(r["error"]) <= 0.05 * r["truth"] for r in single),
            "mean_spread_between_examples": round(statistics.mean(spreads), 2),
        }
        if allr:
            s["all_examples_mean_accuracy"] = round(statistics.mean(r["accuracy"] for r in allr), 3)
        summary[mode] = s
        print(f"  {mode:10s}: " + ", ".join(f"{k} {v}" for k, v in s.items()))
    (outdir / "summary.json").write_text(json.dumps(summary, indent=2))
    print(f"\nPictures with boxes and errors: {outdir}")


if __name__ == "__main__":
    main()
