"""Gate 2a: what a person sees in the same crops, by eye.

This runs **before** any model does, and the reason is 001-FR-014: there is no
point knowing a model got 40% of the kinds right until you know whether a
person got 45% or 95% on the same pixels.  The human number is the ceiling
every model number is printed beside.

    python tools/label.py --crops crops/ --out labels.csv

Walks the crops one at a time and asks for a kind and a count.  `?` means "I
cannot tell", and **that is a real answer, not a skip** -- on a 30 px crop it
is the most useful thing a person can say, and it is counted.

Two labellers, never merged
---------------------------
Claude labels first, then Mohamed spot-checks about thirty of the same crops.
The rows carry a `labeller` column and Mohamed's never overwrite Claude's:
where they disagree, the disagreement is the measurement (data-model.md).
Resolving it by precedence would throw away the only check there is on whether
either labeller is any good.

    python tools/label.py --crops crops/ --out labels.csv --labeller mohamed

Preparing crops to look at
--------------------------
    python tools/label.py --prepare --crops crops/ --out-dir crops/big/

Writes each crop magnified with nearest-neighbour, which is how
`docs/DATA_NOTES.md` says sizes were read.  Magnifying adds no information --
a 30 px crop stays a 30 px crop -- it only makes it large enough to look at.
Smoothing would invent edges, and an invented edge is exactly what a kind
would then get read off.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from takevspay.models import HumanLabel  # noqa: E402

FIELDS = ("crop_sha", "file", "crop_px", "count", "kind", "labeller", "at")

# The shelf's products, read off the crops by eye.
#
# context.md section 5 left this open: "the product list for prompt A is
# written by eye and nobody has counted them yet.  If it runs to hundreds,
# prompt A needs rethinking."  It does not run to hundreds.  MERL is a staged
# shelf of snacks and drinks, and this is what is on it.
#
# Kept deliberately at the level of *kind*, not brand.  "crisps" is a thing a
# person can be right or wrong about at 40 px; "Lay's Classic 45g" is not, and
# scoring against it would measure packaging design rather than the camera.
PRODUCT_LIST = (
    "crisps",
    "chocolate bar",
    "sweets",
    "biscuits",
    "nuts",
    "cereal box",
    "instant noodles",
    "canned drink",
    "bottled drink",
    "bottle or jar",
    "boxed carton",
    "tube or canister",
)


def magnify(image, scale: int = 6):
    """Nearest-neighbour only.  See the module docstring for why."""
    height, width = image.shape[:2]
    return cv2.resize(image, (width * scale, height * scale),
                      interpolation=cv2.INTER_NEAREST)


def sha_of(path: Path) -> str:
    """The cache key: sha256 of the PNG bytes on disk.

    The same function `takevspay/naming.py` keys its cache on, so a human label
    and a model answer about the same crop join without a lookup table.
    """
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_records(crops: Path) -> list[dict]:
    """The crop index written by tools/crops.py, in its written order."""
    index = crops / "crops.json"
    if not index.exists():
        raise SystemExit(
            f"{index} is missing.  Run tools/crops.py first -- gate 2 scores "
            "the crops gate 1 cut, it does not cut new ones."
        )
    return json.loads(index.read_text(encoding="utf-8"))


def prepare(crops: Path, out_dir: Path, scale: int) -> int:
    """Write magnified copies for a labeller to actually look at."""
    records = load_records(crops)
    out_dir.mkdir(parents=True, exist_ok=True)
    written = 0
    for record in records:
        source = crops / record["file"]
        image = cv2.imread(str(source))
        if image is None:
            continue
        cv2.imwrite(str(out_dir / record["file"]), magnify(image, scale))
        written += 1
    print(f"wrote {written} magnified crops to {out_dir}")
    print(f"magnified {scale}x with nearest-neighbour; the widths in "
          "crops.json are the real ones")
    return 0


def existing(out: Path, labeller: str) -> set[str]:
    """Crops this labeller has already done, so a run can be resumed."""
    if not out.exists():
        return set()
    with out.open(newline="", encoding="utf-8") as handle:
        return {
            row["crop_sha"] for row in csv.DictReader(handle)
            if row.get("labeller") == labeller
        }


def append_rows(out: Path, rows: list[HumanLabel], files: dict[str, str],
                widths: dict[str, int]) -> None:
    """Append labels.  Never rewrites a row, never merges two labellers."""
    new = not out.exists()
    with out.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        if new:
            writer.writeheader()
        for row in rows:
            writer.writerow({
                "crop_sha": row.crop_sha,
                "file": files.get(row.crop_sha, ""),
                "crop_px": widths.get(row.crop_sha, ""),
                # An unknown is written as an empty cell, and read back as
                # None.  It is a real answer and it is counted; it is not a
                # missing value and it is never dropped.
                "count": "" if row.count is None else row.count,
                "kind": "" if row.kind is None else row.kind,
                "labeller": row.labeller,
                "at": row.at.isoformat(),
            })


def parse_count(text: str) -> int | None:
    if text.strip() in ("", "?"):
        return None
    try:
        return int(text.strip())
    except ValueError:
        return None


def walk(crops: Path, out: Path, labeller: str, limit: int) -> int:
    """Ask a person, one crop at a time."""
    records = load_records(crops)
    done = existing(out, labeller)

    print(f"{len(records)} crops, {len(done)} already labelled by {labeller}")
    print("\nthe shelf's products:")
    for name in PRODUCT_LIST:
        print(f"  {name}")
    print("\n`?` means you cannot tell.  That is an answer and it is counted.")
    print("blank kind and blank count both mean `?`.  Ctrl-C stops; what is "
          "written stays written.\n")

    rows: list[HumanLabel] = []
    files: dict[str, str] = {}
    widths: dict[str, int] = {}
    try:
        for record in records:
            if len(rows) >= limit:
                break
            path = crops / record["file"]
            if not path.exists():
                continue
            sha = sha_of(path)
            if sha in done:
                continue

            image = cv2.imread(str(path))
            if image is None:
                continue
            cv2.imshow("crop", magnify(image))
            cv2.waitKey(1)

            # The pixel width is deliberately NOT shown.  Knowing a crop is
            # 22 px would push a labeller towards "?" before they had looked,
            # and the point of this pass is what the pixels actually support.
            print(record["file"])
            kind = input("  kind  > ").strip()
            count = input("  count > ").strip()
            rows.append(HumanLabel(
                crop_sha=sha,
                count=parse_count(count),
                kind=kind or None,
                labeller=labeller,
                at=datetime.now(timezone.utc),
            ))
            files[sha] = record["file"]
            widths[sha] = record["crop_px"]
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        cv2.destroyAllWindows()

    if rows:
        append_rows(out, rows, files, widths)
        unknown_kind = sum(1 for r in rows if r.kind is None)
        unknown_count = sum(1 for r in rows if r.count is None)
        print(f"\nwrote {len(rows)} rows to {out} as {labeller!r}")
        print(f"  kind unknown:  {unknown_kind} of {len(rows)}")
        print(f"  count unknown: {unknown_count} of {len(rows)}")
    return 0


def ingest(crops: Path, out: Path, labeller: str, source: Path) -> int:
    """Take labels from a JSON file instead of a keyboard.

    Used for Claude's pass, which looks at the crops rather than typing at a
    prompt.  The rows it writes are identical in every way except the
    `labeller` column, which is the whole point: the two passes are compared,
    not merged.
    """
    records = {r["file"]: r for r in load_records(crops)}
    given = json.loads(source.read_text(encoding="utf-8"))
    done = existing(out, labeller)

    rows: list[HumanLabel] = []
    files: dict[str, str] = {}
    widths: dict[str, int] = {}
    unknown_file = 0
    for entry in given:
        record = records.get(entry["file"])
        if record is None:
            unknown_file += 1
            continue
        path = crops / record["file"]
        if not path.exists():
            unknown_file += 1
            continue
        sha = sha_of(path)
        if sha in done:
            continue
        kind = entry.get("kind")
        count = entry.get("count")
        rows.append(HumanLabel(
            crop_sha=sha,
            count=None if count in ("", "?", None) else int(count),
            kind=None if kind in ("", "?", None) else str(kind),
            labeller=labeller,
            at=datetime.now(timezone.utc),
        ))
        files[sha] = record["file"]
        widths[sha] = record["crop_px"]

    if unknown_file:
        print(f"{unknown_file} entries named a file not in crops.json "
              "and were skipped")
    if rows:
        append_rows(out, rows, files, widths)
    unknown_kind = sum(1 for r in rows if r.kind is None)
    unknown_count = sum(1 for r in rows if r.count is None)
    print(f"wrote {len(rows)} rows to {out} as {labeller!r}")
    print(f"  kind unknown:  {unknown_kind} of {len(rows)}")
    print(f"  count unknown: {unknown_count} of {len(rows)}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--crops", type=Path, default=Path("crops"))
    parser.add_argument("--out", type=Path, default=Path("labels.csv"))
    parser.add_argument("--labeller", default="mohamed",
                        help="whose eyes these are.  Never merged with "
                             "another labeller's rows.")
    parser.add_argument("--limit", type=int, default=1000)
    parser.add_argument("--prepare", action="store_true",
                        help="write magnified copies to look at, label nothing")
    parser.add_argument("--out-dir", type=Path, default=Path("crops/big"))
    parser.add_argument("--scale", type=int, default=6)
    parser.add_argument("--ingest", type=Path,
                        help="read labels from a JSON file instead of asking")
    args = parser.parse_args()

    if args.prepare:
        return prepare(args.crops, args.out_dir, args.scale)
    if args.ingest:
        return ingest(args.crops, args.out, args.labeller, args.ingest)
    return walk(args.crops, args.out, args.labeller, args.limit)


if __name__ == "__main__":
    raise SystemExit(main())
