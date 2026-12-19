"""Project3's '0'/'1' labels flip between rooms. Is the flip constant within one clip
(the number after 'G1234__' in each file name)? Two checks per picture, neither uses
any model: which label has more people (kids outnumber caregivers), and which has
the taller boxes on average (adults are bigger).
Usage: python -P project3_clips.py <data folder>
"""
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

DATA = Path(sys.argv[1])
clips = defaultdict(list)
for split in ("valid", "test"):
    for lab in (DATA / split / "labels").glob("*.txt"):
        gid = lab.name.split("__")[1]
        n = {1: 0, 2: 0}
        h = {1: [], 2: []}
        for line in lab.read_text().split("\n"):
            p = line.split()
            if len(p) == 5 and int(p[0]) in (1, 2):
                n[int(p[0])] += 1
                h[int(p[0])].append(float(p[4]))
        if n[1] and n[2]:
            more = "0" if n[1] > n[2] else "1" if n[2] > n[1] else "="
            taller = "0" if np.mean(h[1]) > np.mean(h[2]) else "1"
            clips[gid].append((more, taller, n[1], n[2]))
print("clip    pictures  '0' has more people in / '1' in  |  '0' taller in / '1' taller in  |  boxes '0' / '1'")
for gid, rows in sorted(clips.items(), key=lambda kv: -len(kv[1])):
    m0 = sum(r[0] == "0" for r in rows)
    m1 = sum(r[0] == "1" for r in rows)
    t0 = sum(r[1] == "0" for r in rows)
    t1 = sum(r[1] == "1" for r in rows)
    print(f"{gid:7} {len(rows):6d}      {m0:5d} / {m1:5d}                 |   {t0:5d} / {t1:5d}              |  "
          f"{sum(r[2] for r in rows):5d} / {sum(r[3] for r in rows):5d}")
