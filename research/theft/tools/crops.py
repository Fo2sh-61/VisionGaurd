"""Gate 1: cut the item-in-hand crops and look at them.

This is the cheapest thing that can end the project, so it runs first and it
costs nothing: no API key and no labelling.  It runs two local models -- pose,
for the hand, and the stock object detector, to cut the crop to the item
itself rather than to the area an item is probably in.  Neither costs a call.

The question it answers is not "can a model read this crop".  It is **can a
person**.  A tub held in an outstretched hand measures about 30 x 30 px in
MERL, and MERL is the generous case -- a staged shelf two metres from the
camera.  If a person cannot tell a bag from a tub at that size, no model will,
and the project is answered for the price of an afternoon.

    python tools/crops.py --count 120 --out crops/

Writes one PNG per crop, a contact sheet tiling them with each one's pixel
width printed on it, and the distribution of those widths -- which is the most
useful number this gate produces, because it says what size the rest of the
work would actually be operating on.

A `~` after the width on a tile means the detector found nothing in that hand
and the crop fell back to a box scaled from shoulder width.  Those crops are
kept, not dropped: how often the detector finds nothing is gate 2's
`item_in_hand` number, and hiding the misses here would flatter it.

Crops are cut at MERL's `INSPECT_PRODUCT` intervals.  That label is defined as
holding a product in the hand, so it says *where to look* with certainty, which
is what gate 1 wants.  It is **not** used as a detector: scoring a detector
against the label that generated its input would measure nothing, and gate 2's
`item_in_hand` finds its own moments (research.md section 2).
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from takevspay import hands, merl  # noqa: E402
from takevspay.models import HeldItem  # noqa: E402

# MERL is 3.5 GB and lives in the sibling project.  It is read, never written.
DEFAULT_MERL = Path("../concealment-poc/data/merl_raw")


def label(image, text: str, height: int = 18):
    """A caption bar under a tile.  Copied from tools/cctv_frames.py::label."""
    bar = np.full((height, image.shape[1], 3), 20, np.uint8)
    cv2.putText(bar, text, (3, height - 5), cv2.FONT_HERSHEY_SIMPLEX,
                0.38, (235, 235, 235), 1, cv2.LINE_AA)
    return np.vstack([image, bar])


def contact_sheet(items: list[tuple[HeldItem, "np.ndarray"]], out: Path,
                  tile: int = 128, columns: int = 10) -> Path:
    """Every crop, tiled, each with its true pixel width printed under it.

    The tiles are magnified to a common size with nearest-neighbour, on
    purpose.  Smoothing invents edges, and an invented edge is exactly what a
    size gets read off -- the same reason `tools/cctv_frames.py` magnifies the
    way it does.  The number under each tile is the real width, not the tile's.
    """
    tiles = []
    for item, patch in items:
        scaled = cv2.resize(patch, (tile, tile), interpolation=cv2.INTER_NEAREST)
        mark = "" if item.box_from == "item" else "~"
        tiles.append(label(scaled, f"{item.video} {item.crop_px}px{mark}"))

    if not tiles:
        raise SystemExit("no crops to tile")

    height = tiles[0].shape[0]
    rows = []
    for start in range(0, len(tiles), columns):
        row = list(tiles[start:start + columns])
        while len(row) < columns:
            row.append(np.full((height, tile, 3), 20, np.uint8))
        rows.append(np.hstack(row))

    out.mkdir(parents=True, exist_ok=True)
    path = out / "contact_sheet.png"
    cv2.imwrite(str(path), np.vstack(rows))
    return path


def distribution(widths: list[int]) -> str:
    """Min, median, max and a histogram of the crop widths.

    Printed rather than plotted because it has to survive being pasted into a
    write-up next to the command that produced it.
    """
    if not widths:
        return "no crops"

    lines = [
        "",
        "crop_px distribution",
        "--------------------",
        f"  n        {len(widths)}",
        f"  min      {min(widths)}",
        f"  median   {int(statistics.median(widths))}",
        f"  mean     {statistics.mean(widths):.1f}",
        f"  max      {max(widths)}",
    ]

    edges = [0, 20, 30, 40, 60, 80, 120, 10_000]
    lines.append("")
    widest = 0
    counts = []
    for low, high in zip(edges, edges[1:]):
        n = sum(1 for w in widths if low <= w < high)
        counts.append((low, high, n))
        widest = max(widest, n)
    for low, high, n in counts:
        name = f"{low:>4}-{high:<5}" if high < 10_000 else f"{low:>4}+     "
        bar = "#" * int(40 * n / widest) if widest else ""
        share = 100.0 * n / len(widths)
        lines.append(f"  {name} {n:>4}  {share:5.1f}%  {bar}")

    # The line that decides the gate, stated rather than left to be eyeballed.
    over_40 = sum(1 for w in widths if w >= 40)
    lines += [
        "",
        f"  at or above 40 px: {over_40} of {len(widths)} "
        f"({100.0 * over_40 / len(widths):.1f}%)",
        "  (40 px is the rough line ../concealment-poc/docs/SOLUTION.md works",
        "   to.  It is a reference point, not a threshold set here.)",
    ]
    return "\n".join(lines)


def collect(merl_root: Path, out: Path, count: int, per_video: int,
            frames_to_try: int,
            use_detector: bool = True) -> list[tuple[HeldItem, "np.ndarray"]]:
    """Cut crops until `count` of them exist, walking videos in sorted order.

    Sorted, and taking a fixed number from each video before moving on, so the
    sample spreads across subjects rather than emptying the first clip.  The
    order is fixed so the same command gives the same crops (Principle VI).
    """
    videos = merl.load_labels(merl_root)
    print(f"{len(videos)} MERL videos, "
          f"{sum(len(v.of(merl.INSPECT_PRODUCT)) for v in videos)} "
          f"Inspect Product intervals")

    pose = hands.open_pose_model()
    detect = hands.open_detect_model() if use_detector else None
    out.mkdir(parents=True, exist_ok=True)

    got: list[tuple[HeldItem, "np.ndarray"]] = []
    attempted = 0
    for video in videos:
        if len(got) >= count:
            break
        intervals = video.of(merl.INSPECT_PRODUCT)
        if not intervals:
            continue
        try:
            path = video.video_path(merl_root)
        except FileNotFoundError as exc:
            print(f"  {video.name}: {exc}")
            continue

        taken = 0
        for interval in intervals:
            if len(got) >= count or taken >= per_video:
                break
            attempted += 1
            item = hands.episode_at(pose, path, video.name,
                                    interval.start, interval.end,
                                    frames_to_try, detect)
            if item is None:
                continue
            image = _frame(path, item.seek_index)
            if image is None:
                continue
            patch = hands.cut(image, item.crop_box)
            if patch.size == 0:
                continue
            name = f"{video.name}_f{item.best_frame:05d}_{item.hand}.png"
            cv2.imwrite(str(out / name), patch)
            got.append((item, patch))
            taken += 1
        print(f"  {video.name}: {taken} crops  (running total {len(got)})")

    # A crop count with no denominator is a rate pretending not to be one.
    missed = attempted - len(got)
    if attempted:
        print(f"\n{len(got)} crops from {attempted} intervals tried; "
              f"{missed} produced no findable wrist "
              f"({100.0 * missed / attempted:.1f}%)")
    if got:
        on_item = sum(1 for item, _ in got if item.box_from == "item")
        print(f"{on_item} of {len(got)} crops were cut to a detected item "
              f"({100.0 * on_item / len(got):.1f}%); the other "
              f"{len(got) - on_item} fell back to a box scaled from shoulder "
              "width and are marked ~ on the sheet")
    return got


def _frame(video: Path, index: int):
    """One frame, 0-based.  Same contract as tools/cctv_frames.py::frame_at."""
    capture = cv2.VideoCapture(str(video))
    if not capture.isOpened():
        return None
    capture.set(cv2.CAP_PROP_POS_FRAMES, index)
    ok, image = capture.read()
    capture.release()
    return image if ok else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--merl", type=Path, default=DEFAULT_MERL,
                        help="MERL root, read-only (default: the sibling's)")
    parser.add_argument("--out", type=Path, default=Path("crops"))
    parser.add_argument("--count", type=int, default=120)
    parser.add_argument("--per-video", type=int, default=4,
                        help="crops taken from one clip before moving on")
    parser.add_argument("--frames", type=int, default=hands.FRAMES_PER_EPISODE,
                        help="frames looked at per interval")
    parser.add_argument("--columns", type=int, default=10)
    parser.add_argument("--no-detector", action="store_true",
                        help="skip the object detector and use the "
                             "shoulder-scaled box everywhere")
    args = parser.parse_args()

    if not args.merl.exists():
        print(f"MERL is not at {args.merl}.  It is 3.5 GB and lives in "
              "../concealment-poc; this project reads it, never copies it.")
        return 1

    got = collect(args.merl, args.out, args.count, args.per_video, args.frames,
                  use_detector=not args.no_detector)
    if not got:
        print("no crops produced")
        return 1

    sheet = contact_sheet(got, args.out, columns=args.columns)
    widths = [item.crop_px for item, _ in got]
    print(distribution(widths))

    # The records, so gate 2 scores the same crops rather than cutting new ones.
    index = args.out / "crops.json"
    index.write_text(json.dumps([
        {
            "file": f"{item.video}_f{item.best_frame:05d}_{item.hand}.png",
            "video": item.video,
            "first_frame": item.first_frame,
            "last_frame": item.last_frame,
            "best_frame": item.best_frame,
            "hand": item.hand,
            "crop_box": list(item.crop_box),
            "crop_px": item.crop_px,
            "shoulder_px": round(item.shoulder_px, 2),
            "box_from": item.box_from,
            "detected_as": item.detected_as,
        }
        for item, _ in got
    ], indent=2), encoding="utf-8")

    print(f"\nwrote {sheet}")
    print(f"wrote {index}")
    print("\nNow open the contact sheet and look at it.  That is the gate.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
