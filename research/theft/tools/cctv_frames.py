"""Look at real supermarket CCTV, and read sizes off it with a ruler.

The question this exists to answer: **how many pixels wide is a product on a
shelf, on the cameras a supermarket actually has?**

There is no automatic answer.  A product detector would beg the question -- it
is the thing being decided.  So this tool does not invent a number.  It pulls
frames out of real footage and draws a magnified crop with a pixel ruler over
it, and a human reads the size off.  Numbers measured this way go into
`docs/DATA_NOTES.md` marked as measured by eye, never as computed.

Two commands:

    python tools/cctv_frames.py contact --out frames/
        one frame from every video, tiled, so you can see which clips show an
        aisle at all.

    python tools/cctv_frames.py strip --video <name> --out frames/
        six frames spread across one video, full size.

    python tools/cctv_frames.py crop --video <name> --frame 300 \
        --box 120 200 300 320 --out frames/
        that box, blown up, with a tick every 10 source pixels.

**Absolute pixels here are the upload's pixels, not a camera's.**  These clips
were re-encoded by whoever posted them.  What survives a resize is a *ratio* --
how wide a thing is compared with the whole frame -- so every measurement is
recorded as a fraction of frame width and converted afterwards.  A clip at
704x576 is native D1 and probably never was resized, but "probably" is not a
licence to quote its pixels as a camera's.

Footage lives in the sibling research project and is read, never written:
`../concealment-poc/data/scene_videos/`, with provenance in its `manifest.csv`.
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

DEFAULT_VIDEOS = Path("../concealment-poc/data/scene_videos")


def load_manifest(root: Path) -> dict:
    """Read the manifest the sibling project wrote when it downloaded these."""
    path = root / "manifest.csv"
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8") as fh:
        return {row["file"]: row for row in csv.DictReader(fh)}


def frame_at(video: Path, index: int):
    """One frame, 0-based, or None if it could not be read."""
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        return None
    cap.set(cv2.CAP_PROP_POS_FRAMES, index)
    ok, image = cap.read()
    cap.release()
    return image if ok else None


def frame_count(video: Path) -> int:
    cap = cv2.VideoCapture(str(video))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    cap.release()
    return n


def label(image, text: str):
    """Caption across the top, dark box behind it so it stays readable."""
    out = image.copy()
    cv2.rectangle(out, (0, 0), (out.shape[1], 22), (0, 0, 0), -1)
    cv2.putText(out, text, (4, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                (255, 255, 255), 1, cv2.LINE_AA)
    return out


def contact(root: Path, out: Path, tile: int, columns: int) -> int:
    """One mid-video frame from every clip, tiled into a single sheet."""
    manifest = load_manifest(root)
    videos = sorted(root.glob("*.mp4"))
    if not videos:
        print(f"no videos under {root}")
        return 1

    tiles = []
    for video in videos:
        n = frame_count(video)
        image = frame_at(video, n // 2)
        if image is None:
            print(f"  could not read {video.name}")
            continue
        h, w = image.shape[:2]
        scaled = cv2.resize(image, (tile, int(tile * h / w)))
        meta = manifest.get(video.name, {})
        tiles.append(label(scaled, f"{video.name[:34]} {w}x{h}"))
        print(f"  {video.name}  {w}x{h}  {meta.get('meaning', '?')}")

    height = max(t.shape[0] for t in tiles)
    rows = []
    for start in range(0, len(tiles), columns):
        row = [cv2.copyMakeBorder(t, 0, height - t.shape[0], 0, 0,
                                  cv2.BORDER_CONSTANT, value=(20, 20, 20))
               for t in tiles[start:start + columns]]
        while len(row) < columns:
            row.append(np.full((height, tile, 3), 20, np.uint8))
        rows.append(np.hstack(row))

    out.mkdir(parents=True, exist_ok=True)
    path = out / "contact_sheet.png"
    cv2.imwrite(str(path), np.vstack(rows))
    print(f"wrote {path}  ({len(tiles)} clips)")
    return 0


def strip(root: Path, name: str, out: Path, count: int) -> int:
    """Frames spread evenly across one clip, full size, written separately."""
    video = root / name
    if not video.exists():
        print(f"no such video: {video}")
        return 1
    n = frame_count(video)
    out.mkdir(parents=True, exist_ok=True)
    stem = video.stem
    for k in range(count):
        index = int((k + 0.5) * n / count)
        image = frame_at(video, index)
        if image is None:
            continue
        h, w = image.shape[:2]
        path = out / f"{stem}_f{index:05d}.png"
        cv2.imwrite(str(path), label(image, f"{stem}  frame {index}/{n}  {w}x{h}"))
        print(f"wrote {path}")
    return 0


def crop(root: Path, name: str, index: int, box, scale: int, tick: int,
         out: Path) -> int:
    """A box blown up with nearest-neighbour, ruled every `tick` source pixels.

    Nearest-neighbour on purpose: smoothing invents edges that were never in
    the footage, and an invented edge is exactly what a size gets read off.
    """
    video = root / name
    image = frame_at(video, index)
    if image is None:
        print(f"could not read frame {index} of {video}")
        return 1

    x0, y0, x1, y1 = box
    h, w = image.shape[:2]
    x0, x1 = max(0, x0), min(w, x1)
    y0, y1 = max(0, y0), min(h, y1)
    patch = image[y0:y1, x0:x1]
    if patch.size == 0:
        print("that box is empty")
        return 1

    big = cv2.resize(patch, None, fx=scale, fy=scale,
                     interpolation=cv2.INTER_NEAREST)
    for k in range((x1 - x0) // tick + 1):
        x = k * tick * scale
        cv2.line(big, (x, 0), (x, 14), (0, 0, 255), 1)
        cv2.putText(big, str(x0 + k * tick), (x + 2, 26),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0, 0, 255), 1, cv2.LINE_AA)
    for k in range((y1 - y0) // tick + 1):
        y = k * tick * scale
        cv2.line(big, (0, y), (14, y), (0, 255, 255), 1)
        cv2.putText(big, str(y0 + k * tick), (18, y + 12),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0, 255, 255), 1, cv2.LINE_AA)

    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{video.stem}_f{index:05d}_crop.png"
    cv2.imwrite(str(path), big)
    print(f"wrote {path}   frame is {w}x{h}, tick every {tick} source px")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["contact", "strip", "crop"])
    ap.add_argument("--root", type=Path, default=DEFAULT_VIDEOS)
    ap.add_argument("--out", type=Path, default=Path("frames"))
    ap.add_argument("--video", help="file name inside --root")
    ap.add_argument("--frame", type=int, default=0)
    ap.add_argument("--box", type=int, nargs=4, metavar=("X0", "Y0", "X1", "Y1"))
    ap.add_argument("--count", type=int, default=6)
    ap.add_argument("--scale", type=int, default=6)
    ap.add_argument("--tick", type=int, default=10)
    ap.add_argument("--tile", type=int, default=352)
    ap.add_argument("--columns", type=int, default=5)
    args = ap.parse_args()

    if args.command == "contact":
        return contact(args.root, args.out, args.tile, args.columns)
    if not args.video:
        print("--video is required for this command")
        return 1
    if args.command == "strip":
        return strip(args.root, args.video, args.out, args.count)
    if not args.box:
        print("--box X0 Y0 X1 Y1 is required for crop")
        return 1
    return crop(args.root, args.video, args.frame, args.box, args.scale,
                args.tick, args.out)


if __name__ == "__main__":
    raise SystemExit(main())
