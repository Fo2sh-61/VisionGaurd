"""Run the child/adult reader on a folder of saved crops and compare with the known answers.

    python engine/tools/check_child_adult.py E:\\StandaloneTests\\KidAdultTest\\ready_for_vg\\check

The folder holds pictures and an `expected.json` ({"file.png": chance, ...}). Prints the
largest difference and how many get the same call (child at 0.5 or more). Exit 0 when the
largest difference is under 0.02 and every call is the same; 1 otherwise or when the
reader cannot start. GPU only.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "engine"))

PASS_DIFF = 0.02


def check(folder: Path, reader) -> tuple[float, int, int]:
    """(largest difference, same-call count, total) for a started reader."""
    import cv2

    expected = json.loads((folder / "expected.json").read_text())
    names = sorted(expected)
    got = reader.chances([cv2.imread(str(folder / n)) for n in names])
    if any(g is None for g in got):
        raise RuntimeError(reader.reason or "a crop was not read")
    worst = max(abs(g - expected[n]) for n, g in zip(names, got))
    same = sum((g >= 0.5) == (expected[n] >= 0.5) for n, g in zip(names, got))
    return worst, same, len(names)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    from vg import config as vgconfig
    from vg.infer.child_adult import ChildAdultReader

    cfg = vgconfig.load()
    reader = ChildAdultReader(cfg.models["child_adult"])
    reader.start()
    if not reader.wait(600):
        print(f"reader is not ready: {reader.reason}")
        return 1
    worst, same, total = check(Path(argv[1]), reader)
    print(f"largest difference {worst:.4f} (pass mark {PASS_DIFF}); same call {same} of {total}")
    ok = worst < PASS_DIFF and same == total
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
