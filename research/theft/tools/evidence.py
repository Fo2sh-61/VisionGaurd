"""Put every cached model reply next to the crop it was about, and look.

    python tools/evidence.py

The question this answers is "did the model really say that, about that
picture" -- and it answers it by showing both, rather than by asserting it.

Nothing on the sheet is generated. The text is the **raw response bytes**,
read out of `cache/*.json`, which `takevspay/naming.py` writes before it parses
anything. The picture is the exact PNG whose sha256 is that reply's cache key,
so a reply cannot be shown against the wrong crop: the key *is* the hash of the
bytes being displayed.

Why this exists as a command rather than a one-off script: Principle I says
every claim is reproducible with a command written next to it, and "the model
identified these" is a claim. It is also the cheapest way to catch the failure
that matters most here -- a model answering confidently about a crop with no
item in it, which reads as an identification and is really a guess.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

TILE = 170
CAPTION = 64


def crops_by_sha(crops: Path) -> dict[str, Path]:
    """sha256 of the bytes on disk -> the file.

    Recomputed here rather than read from an index, so the join is against the
    pixels actually being shown.
    """
    out = {}
    for png in sorted(crops.glob("*.png")):
        out[hashlib.sha256(png.read_bytes()).hexdigest()] = png
    return out


def human_labels(path: Path) -> dict[str, tuple[str, str]]:
    if not path.exists():
        return {}
    out = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            out[row["crop_sha"]] = (row["kind"] or "?", row["count"] or "?")
    return out


def gather(cache: Path, crops: Path, labels: Path) -> list[dict]:
    by_sha = crops_by_sha(crops)
    human = human_labels(labels)
    rows = []
    for path in sorted(cache.glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        sha = record.get("crop_sha")
        png = by_sha.get(sha)
        if png is None:
            # A reply whose crop is no longer on disk.  Skipped rather than
            # shown against a lookalike -- the whole point is the join.
            continue
        raw = record.get("raw", "")
        try:
            parsed = json.loads(raw)
            kind, count = parsed.get("kind"), parsed.get("count")
        except (ValueError, AttributeError):
            kind = count = None
        kind_h, count_h = human.get(sha, ("?", "?"))
        rows.append({
            "crop": png,
            "raw": raw,
            "kind": kind,
            "count": count,
            "human_kind": kind_h,
            "human_count": count_h,
            "model": record.get("model", "?"),
            "prompt_version": record.get("prompt_version", "?"),
            "with_list": record.get("with_list"),
        })
    return rows


def tile_for(row: dict):
    image = cv2.imread(str(row["crop"]))
    if image is None:
        return None
    big = cv2.resize(image, (TILE, TILE), interpolation=cv2.INTER_NEAREST)
    bar = np.full((CAPTION, TILE, 3), 20, np.uint8)
    kind = row["kind"] if row["kind"] else "null"
    count = row["count"] if row["count"] is not None else "?"
    lines = [
        f"M: {kind} x{count}",
        f"H: {row['human_kind']} x{row['human_count']}",
        row["crop"].name[:22],
    ]
    for i, text in enumerate(lines):
        cv2.putText(bar, text, (3, 18 + i * 17), cv2.FONT_HERSHEY_SIMPLEX,
                    0.38, (235, 235, 235), 1, cv2.LINE_AA)
    return np.vstack([big, bar])


def sheet(rows: list[dict], out: Path, columns: int) -> Path:
    tiles = [t for t in (tile_for(r) for r in rows) if t is not None]
    if not tiles:
        raise SystemExit("no cached replies to show")
    grid = []
    height = TILE + CAPTION
    for start in range(0, len(tiles), columns):
        row = list(tiles[start:start + columns])
        while len(row) < columns:
            row.append(np.full((height, TILE, 3), 20, np.uint8))
        grid.append(np.hstack(row))
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), np.vstack(grid))
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--crops", type=Path, default=Path("crops"))
    parser.add_argument("--cache", type=Path, default=Path("cache"))
    parser.add_argument("--labels", type=Path, default=Path("labels.csv"))
    parser.add_argument("--out", type=Path,
                        default=Path("crops/evidence.png"))
    parser.add_argument("--columns", type=int, default=6)
    args = parser.parse_args()

    rows = gather(args.cache, args.crops, args.labels)
    if not rows:
        print(f"no cached replies under {args.cache}")
        return 1

    for row in rows:
        print(f"{row['crop'].name:<30} {row['raw']!r}")

    models = sorted({r["model"] for r in rows})
    versions = sorted({str(r["prompt_version"]) for r in rows})
    with_list = sum(1 for r in rows if r["with_list"])
    print()
    print(f"{len(rows)} cached replies")
    print(f"  model(s):        {', '.join(models)}")
    print(f"  prompt version:  {', '.join(versions)}")
    print(f"  with the list:   {with_list}   without: {len(rows) - with_list}")

    # The line worth reading twice: the model naming something a person could
    # not.  It is not automatically wrong -- a model may genuinely see more --
    # but it is where a guess would hide, so it is counted and printed.
    over = [r for r in rows if r["kind"] and r["human_kind"] == "?"]
    print(f"  named where the person could not: {len(over)} of {len(rows)}")
    if over:
        print("    (not automatically wrong, but it is where a guess hides)")

    path = sheet(rows, args.out, args.columns)
    print(f"\nwrote {path}")
    print("M is the model, H is the human, on the same pixels.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
