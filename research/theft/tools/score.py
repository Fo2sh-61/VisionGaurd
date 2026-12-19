"""Gate 2: ask the model, then print the numbers beside the human's.

    python tools/score.py identify --crops crops/ --count 100
    python tools/score.py report   --labels labels.csv
    python tools/score.py report   --labels labels.csv --offline

`identify` asks. `report` counts. They are separate commands because asking
costs quota and counting does not, so counting can be redone as often as
wanted, for free, from the cache.

`--offline` refuses to make any call at all. Running `report` twice, once
online and once offline, must give identical numbers -- that is SC-007, and it
is the only thing that makes "same clip, same answer" true of a system built on
a language model. The cache is what provides it; the model does not
(research.md section 6).

Every number printed carries its sample size, the model id and the prompt
version that produced it (001-FR-018).
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from takevspay import merl, naming, scoring, shelf  # noqa: E402
from takevspay.scoring import Answered  # noqa: E402
from tools.label import PRODUCT_LIST  # noqa: E402


def load_crops(crops: Path) -> list[dict]:
    index = crops / "crops.json"
    if not index.exists():
        raise SystemExit(f"{index} is missing.  Run tools/crops.py first.")
    # Sorted, so two runs walk the crops in the same order and spend quota on
    # the same ones (Principle VI).
    return sorted(json.loads(index.read_text(encoding="utf-8")),
                  key=lambda r: r["file"])


def load_labels(path: Path) -> dict[tuple[str, str], dict]:
    """Human labels, keyed by (crop_sha, labeller).

    Two labellers are kept apart on purpose.  Merging them would resolve
    disagreement by precedence, and the disagreement is the measurement
    (data-model.md).
    """
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    out: dict[tuple[str, str], dict] = {}
    for row in rows:
        key = (row["crop_sha"], row.get("labeller", ""))
        # First row wins, so a re-run never silently replaces an earlier answer.
        out.setdefault(key, row)
    return out


def _as_count(text: str | None) -> int | None:
    if text is None or text.strip() == "":
        return None
    try:
        return int(text)
    except ValueError:
        return None


def identify(crops: Path, cache: Path, count: int, model: str,
             offline: bool, prompt_version: str = naming.PROMPT_VERSION) -> int:
    """Ask both prompts about each crop, resuming from the cache.

    Stops cleanly when the quota is spent and says how many are left, so the
    next run picks up rather than starting over (contracts/naming.md).
    """
    records = load_crops(crops)[:count]
    namer = naming.Namer(model=model, cache_dir=cache,
                         products=PRODUCT_LIST, offline=offline,
                         prompt_version=prompt_version)

    asked = cached = 0
    for i, record in enumerate(records, 1):
        path = crops / record["file"]
        if not path.exists():
            continue
        crop_png = path.read_bytes()
        for with_list in (True, False):
            before = namer.calls_made
            try:
                namer.identify(crop_png, with_list=with_list)
            except naming.QuotaExhausted as exc:
                left = len(records) - i + 1
                print(f"\nquota spent after {asked} calls.")
                print(f"{left} of {len(records)} crops still to do.")
                print("Everything already answered is cached.  Run the same "
                      "command again when the quota resets; it resumes.")
                print(f"\n  {exc}")
                return 2
            except naming.WouldCallNetwork:
                print(f"{record['file']}: not cached, and --offline was asked "
                      "for")
                return 2
            if namer.calls_made > before:
                asked += 1
            else:
                cached += 1
        if i % 10 == 0 or i == len(records):
            print(f"  {i}/{len(records)} crops  "
                  f"({asked} calls made, {cached} from cache)")

    print(f"\n{len(records)} crops, two prompts each.")
    print(f"{asked} calls made, {cached} answers already cached.")
    print(f"model: {model}   prompt version: {naming.PROMPT_VERSION}")
    return 0


def answers_for(records: list[dict], crops: Path, cache: Path, model: str,
                labels: dict, labeller: str, with_list: bool,
                prompt_version: str = naming.PROMPT_VERSION) -> list[Answered]:
    """Join the model's answers to the human's, crop by crop.

    Only crops this labeller actually labelled are included.  Scoring a model
    against a crop nobody looked at would be scoring it against nothing.
    """
    namer = naming.Namer(model=model, cache_dir=cache,
                         products=PRODUCT_LIST, offline=True,
                         prompt_version=prompt_version)
    out: list[Answered] = []
    for record in records:
        path = crops / record["file"]
        if not path.exists():
            continue
        crop_png = path.read_bytes()
        sha = naming.crop_sha(crop_png)
        human = labels.get((sha, labeller))
        if human is None:
            continue
        try:
            answer = namer.identify(crop_png, with_list=with_list)
        except naming.WouldCallNetwork:
            # Not asked yet.  Left out of the table rather than counted as an
            # unknown -- "the model declined" and "the model was never asked"
            # are different things and must not share a column.
            continue
        out.append(Answered(
            crop_sha=sha,
            crop_px=record["crop_px"],
            box_from=record.get("box_from", "shoulder"),
            model_kind=answer.kind,
            model_count=answer.count,
            human_kind=human.get("kind") or None,
            human_count=_as_count(human.get("count")),
        ))
    return out


def report(crops: Path, cache: Path, labels_path: Path, model: str,
           labeller: str, with_shelf: bool = False,
           merl_root: Path | None = None, videos: int = 3,
           shelf_labels: Path | None = None,
           prompt_version: str = naming.PROMPT_VERSION) -> int:
    records = load_crops(crops)
    labels = load_labels(labels_path)
    if not labels:
        raise SystemExit(
            f"{labels_path} has no rows.  The human ceiling comes first: "
            "001-FR-014 says no model number is produced without it."
        )

    labellers = sorted({who for _, who in labels})
    print(f"model: {model}   prompt version: {prompt_version}")
    print(f"crops: {len(records)}   labellers: {', '.join(labellers)}")
    print(f"scored against: {labeller}")

    # The two gate 4 rows: filled when asked for, printed empty otherwise, so
    # the table always shows ten numbers and says which of them are missing
    # rather than quietly leaving two out (SC-002).
    shelf_table = scoring.shelf_rows()
    if with_shelf:
        truth = [t for t in load_shelf_labels(shelf_labels)
                 if t["direction"] in ("take", "put_back")]
        if not truth:
            print("\n--with-shelf was asked for, but no hand-read shelf "
                  "labels exist.  The two rows stay empty and say so.")
        else:
            events = detect_shelf(merl_root, videos)
            shelf_table = [scoring.score_shelf(events, truth, "take"),
                           scoring.score_shelf(events, truth, "put_back")]

    any_rows = False
    for with_list in (True, False):
        rows = answers_for(records, crops, cache, model, labels, labeller,
                           with_list, prompt_version)
        heading = ("with the product list" if with_list
                   else "without the product list")
        print(f"\n\n=== {heading} ===  (001-FR-007)")
        if not rows:
            print("no answers cached for this prompt.  Run "
                  "`tools/score.py identify` first.")
            continue
        any_rows = True
        table = (shelf_table
                 + [scoring.score_item_in_hand(rows, attempted=len(rows))]
                 + scoring.score_kind(rows, PRODUCT_LIST)
                 + scoring.score_count(rows, PRODUCT_LIST))
        print(scoring.render(table))
        print()
        print(scoring.unknown_report(rows, PRODUCT_LIST))

    if not any_rows:
        return 2

    # Both labellers on the same crops, when both exist.  Never merged: the
    # gap between them is what says whether either is any good.
    if len(labellers) > 1:
        print("\n\n=== the two labellers, on the crops they share ===")
        print(disagreement(records, crops, labels, labellers))

    print("\n\nWhat these numbers are not")
    print("  - There is no wrong rate for item_in_hand.  MERL labels no")
    print("    empty-handed intervals, so there is nothing to be wrong about.")
    print("  - take and put_back are gate 4 and are not measured here.")
    print("  - One camera, directly overhead, one staged shelf.  Principle VII")
    print("    is not satisfied by this table and does not claim to be.")
    return 0


def disagreement(records: list[dict], crops: Path, labels: dict,
                 labellers: list[str]) -> str:
    """How often two people looking at the same crop said the same thing."""
    a, b = labellers[0], labellers[1]
    both = agree_kind = agree_count = 0
    for record in records:
        path = crops / record["file"]
        if not path.exists():
            continue
        sha = naming.crop_sha(path.read_bytes())
        first, second = labels.get((sha, a)), labels.get((sha, b))
        if first is None or second is None:
            continue
        both += 1
        if (naming.fold_to_list(first.get("kind") or None, PRODUCT_LIST)
                == naming.fold_to_list(second.get("kind") or None,
                                       PRODUCT_LIST)):
            agree_kind += 1
        if _as_count(first.get("count")) == _as_count(second.get("count")):
            agree_count += 1
    if both == 0:
        return f"  {a} and {b} have no crops in common yet"
    return "\n".join([
        f"  {a} vs {b}, on {both} crops they both looked at",
        f"    same kind:  {agree_kind:>3} / {both}  "
        f"({100.0 * agree_kind / both:.1f}%)",
        f"    same count: {agree_count:>3} / {both}  "
        f"({100.0 * agree_count / both:.1f}%)",
        "  Disagreement here is the honest width of the human ceiling, not an",
        "  error to be resolved.",
    ])


# --- gate 4 -----------------------------------------------------------------

SHELF_FIELDS = ("video", "direction", "frame", "pair", "labeller")

# How far either side of a hand-at-shelf interval to look.  Two thirds of a
# second at 30 fps: far enough that the arm is out of the way, close enough
# that nothing else has happened.
SHELF_MARGIN = 20


def shelf_pairs(merl_root: Path, videos: int):
    """Candidate moments, found **without** this project's own detector.

    MERL labels where a hand reaches into the shelf and retracts from it.  It
    does not label what happened to the shelf -- that is the ground truth this
    dataset does not have -- but it does say *when to look*, and it says it
    independently of `takevspay/shelf.py`.

    That independence is the point.  Labelling only the moments the detector
    already flagged would measure how often it agrees with itself and would
    never once see what it missed.
    """
    out = []
    for video in merl.load_labels(merl_root)[:videos]:
        retracts = video.of(merl.RETRACT_FROM_SHELF)
        for reach in video.of(merl.REACH_TO_SHELF):
            after = [r for r in retracts if r.start >= reach.end]
            if not after:
                continue
            retract = after[0]
            out.append({
                "video": video.name,
                "before": max(1, reach.start - SHELF_MARGIN),
                "after": retract.end + SHELF_MARGIN,
                "frame": (reach.end + retract.start) // 2,
            })
    return out


def prepare_shelf(merl_root: Path, out_dir: Path, videos: int,
                  limit: int) -> int:
    """Write before/after pictures of the shelf for a person to read."""
    import cv2
    import numpy as np

    by_name = {v.name: v for v in merl.load_labels(merl_root)}
    pairs = shelf_pairs(merl_root, videos)[:limit]
    out_dir.mkdir(parents=True, exist_ok=True)
    index = []
    for i, pair in enumerate(pairs):
        video = by_name[pair["video"]]
        try:
            path = video.video_path(merl_root)
        except FileNotFoundError:
            continue
        whole = {}
        capture = cv2.VideoCapture(str(path))
        for which in ("before", "after"):
            capture.set(cv2.CAP_PROP_POS_FRAMES, pair[which] - 1)
            ok, image = capture.read()
            if ok:
                whole[which] = image
        capture.release()
        if len(whole) != 2:
            continue
        # **Both shelf regions, not just the first.**  Looking at only
        # MERL_SHELVES[0] produced forty pairs of an untouched wall of
        # identical boxes: in this footage the shopper works at the right-hand
        # shelf, and the left one barely moves all clip.  Reading the wrong
        # shelf would have measured nothing and looked like a detector that
        # never fires.
        for region, box in enumerate(shelf.MERL_SHELVES):
            crops = {w: shelf._region(img, box) for w, img in whole.items()}
            gap = np.full((crops["before"].shape[0], 8, 3), 40, np.uint8)
            name = (f"{i:03d}r{region}_{pair['video']}"
                    f"_f{pair['frame']:05d}.png")
            cv2.imwrite(str(out_dir / name),
                        np.hstack([crops["before"], gap, crops["after"]]))
            index.append(dict(pair, pair=name, region=region,
                              region_box=list(box)))
    (out_dir / "pairs.json").write_text(json.dumps(index, indent=2),
                                        encoding="utf-8")
    print(f"wrote {len(index)} before/after pairs to {out_dir}")
    print("left half is before the hand reached in, right half is after it "
          "came out.")
    print("MERL has no shelf ground truth, so these have to be read by eye.")
    return 0


def ingest_shelf(source: Path, out: Path, labeller: str) -> int:
    """Write hand-read shelf labels.

    `nothing` rows are kept, not dropped.  A moment where a hand went in and
    the shelf came back unchanged is what makes a wrong rate possible at all;
    without those rows the detector could only ever be right.
    """
    given = json.loads(source.read_text(encoding="utf-8"))
    new = not out.exists()
    with out.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=SHELF_FIELDS)
        if new:
            writer.writeheader()
        for row in given:
            writer.writerow({
                "video": row["video"],
                "direction": row["direction"],
                "frame": row["frame"],
                "pair": row.get("pair", ""),
                "labeller": labeller,
            })
    counts = {}
    for row in given:
        counts[row["direction"]] = counts.get(row["direction"], 0) + 1
    print(f"wrote {len(given)} shelf labels to {out} as {labeller!r}")
    for direction, n in sorted(counts.items()):
        print(f"  {direction:<10} {n}")
    return 0


def load_shelf_labels(path) -> list[dict]:
    if path is None or not Path(path).exists():
        return []
    with Path(path).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def detect_shelf(merl_root: Path, videos: int) -> list:
    """Run the detector over the same videos the labels came from."""
    events = []
    pose = shelf.open_pose_model()
    for video in merl.load_labels(merl_root)[:videos]:
        try:
            path = video.video_path(merl_root)
        except FileNotFoundError:
            continue
        print(f"  reading the shelf in {video.name} ...", flush=True)
        events.extend(shelf.shelf_events(path, video.name, pose_model=pose))
    return events


def shelf_command(merl_root: Path, videos: int, labels_path: Path) -> int:
    truth = load_shelf_labels(labels_path)
    if not truth:
        raise SystemExit(
            f"{labels_path} has no rows.  MERL has no shelf ground truth at "
            "all, so gate 4 cannot be scored until a person has read a "
            "sample by eye.  Start with:\n"
            "  python tools/score.py shelf --prepare"
        )
    events = detect_shelf(merl_root, videos)
    real = [t for t in truth if t["direction"] in ("take", "put_back")]
    print(f"\n{len(events)} shelf events detected; {len(real)} hand-read "
          f"events to score against, and {len(truth) - len(real)} moments a "
          "person read as nothing happening")
    print()
    print(scoring.render([scoring.score_shelf(events, real, "take"),
                          scoring.score_shelf(events, real, "put_back")]))
    print()
    print(scoring.bracket_widths(events))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command",
                        choices=("identify", "report", "shelf"))
    parser.add_argument("--crops", type=Path, default=Path("crops"))
    parser.add_argument("--cache", type=Path, default=naming.CACHE_DIR)
    parser.add_argument("--labels", type=Path, default=Path("labels.csv"))
    parser.add_argument("--labeller", default="claude",
                        help="whose labels the model is scored against")
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--model", default=naming.DEFAULT_MODEL)
    parser.add_argument("--prompt-version", default=naming.PROMPT_VERSION,
                        help="read answers cached under an older wording.  "
                             "They stay readable and stay labelled; they are "
                             "never mixed with a newer wording's.")
    parser.add_argument("--offline", action="store_true",
                        help="make no network call; answer only from cache")
    parser.add_argument("--merl", type=Path,
                        default=Path("../concealment-poc/data/merl_raw"))
    parser.add_argument("--videos", type=int, default=3)
    parser.add_argument("--shelf-labels", type=Path,
                        default=Path("labels_shelf.csv"))
    parser.add_argument("--prepare", action="store_true",
                        help="shelf: write before/after pictures to read")
    parser.add_argument("--pairs-dir", type=Path, default=Path("shelf_pairs"))
    parser.add_argument("--ingest", type=Path,
                        help="shelf: read labels from a JSON file")
    parser.add_argument("--limit", type=int, default=40)
    parser.add_argument("--with-shelf", action="store_true",
                        help="report: fill the two gate 4 rows")
    args = parser.parse_args()

    if args.command == "identify":
        return identify(args.crops, args.cache, args.count, args.model,
                        args.offline, args.prompt_version)
    if args.command == "shelf":
        if args.prepare:
            return prepare_shelf(args.merl, args.pairs_dir, args.videos,
                                 args.limit)
        if args.ingest:
            return ingest_shelf(args.ingest, args.shelf_labels, args.labeller)
        return shelf_command(args.merl, args.videos, args.shelf_labels)
    return report(args.crops, args.cache, args.labels, args.model,
                  args.labeller, args.with_shelf, args.merl, args.videos,
                  args.shelf_labels, args.prompt_version)


if __name__ == "__main__":
    raise SystemExit(main())
