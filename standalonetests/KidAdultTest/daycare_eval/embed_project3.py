"""Features for re-teaching with Project3 added. Uses the app's own reader (taught.TaughtEngine:
SigLIP2 picture half, SigLIP processor, length-1 features), exactly as siglip2_features.npz.

Writes <out>/project3_features.npz with, per labelled person:
  crop_emb, crop_label (1 child, 0 adult), crop_h, crop_frame
and per picture: frame_key, frame_split (valid/test/train), frame_clip,
  frame_near (the daycare picture it looks most like, grey vs grey; '' for train)
and <out>/daycare_grey416.npz: the daycare people, same order as siglip2_features.npz,
  read after the picture is made grey and squeezed to 416 x 416 (how Project3 was made).

Project3 labels:
  valid/test: <eval_set> (already sorted by prepare_project3.py, checked by eye)
  train: Roboflow turned/blurred these; one version per source picture is used.
    '0'/'1' sorted per picture like prepare_project3.py, but by box AREA, not height
    (a turned picture swaps height and width); pictures without clear evidence take
    their clip's answer only if 90 % of the clip agrees, else they are left out.
Usage: python -P embed_project3.py <project3 data> <eval_set> <daycare data> <daycare_eval> <out>
"""
import sys
import time
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
import torch

P3, EVAL_SET, DAY, EV, OUT = (Path(a) for a in sys.argv[1:6])
sys.path.insert(0, str(EV.parent))
from ages import AgeEngine  # noqa: E402
from taught import TaughtEngine  # noqa: E402

SIZE = (1138, 640)
eng = TaughtEngine(AgeEngine())


def embed(images_bgr):
    out = []
    with torch.inference_mode():
        for s in range(0, len(images_bgr), 32):
            rgb = [cv2.cvtColor(c, cv2.COLOR_BGR2RGB) for c in images_bgr[s:s + 32]]
            px = eng.proc(images=rgb, return_tensors="pt")["pixel_values"].to(eng.device, eng.dtype)
            v = eng.net(pixel_values=px).pooler_output.float()
            out.append((v / v.norm(dim=-1, keepdim=True)).cpu().numpy().astype(np.float16))
    return np.concatenate(out) if out else np.zeros((0, 768), np.float16)


def grey(img):
    return cv2.cvtColor(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)


def boxes(rows, w, h):
    out = []
    for c, cx, cy, bw, bh in rows:
        x1, y1 = max(0, round((cx - bw / 2) * w)), max(0, round((cy - bh / 2) * h))
        x2, y2 = min(w, round((cx + bw / 2) * w)), min(h, round((cy + bh / 2) * h))
        if x2 - x1 >= 4 and y2 - y1 >= 4:
            out.append(((x1, y1, x2, y2), c))
    return out


def read_rows(path):
    rows = []
    for line in path.read_text().split("\n") if path.exists() else []:
        p = line.split()
        if len(p) == 5:
            rows.append((int(p[0]), *map(float, p[1:])))
    return rows


start = time.time()

# ---- daycare: grey frames (for "which daycare picture is this like") and grey-416 people
day_keys, day_frames_grey, day_grey416, check = [], [], [], []
seen = set()
todo = []
for split in ("train", "valid", "test"):
    for img in sorted((DAY / split / "images").glob("*.jpg")):
        key = img.name.split(".rf.")[0]
        if key not in seen:
            seen.add(key)
            todo.append((key, img, DAY / split / "labels" / (img.stem + ".txt")))
for n, (key, img, lab) in enumerate(todo):
    src = cv2.imread(str(img))
    if src is None:
        continue
    people = boxes([r for r in read_rows(lab) if r[0] in (0, 1)], *SIZE)
    if not people:
        continue
    colour = cv2.resize(src, SIZE, interpolation=cv2.INTER_LINEAR)
    small = cv2.resize(grey(cv2.resize(src, (416, 416), interpolation=cv2.INTER_LINEAR)), SIZE,
                       interpolation=cv2.INTER_LINEAR)
    day_keys.append(key)
    day_frames_grey.append(embed([grey(colour)])[0])
    day_grey416.append(embed([small[y1:y2, x1:x2] for (x1, y1, x2, y2), _ in people]))
    if len(check) < 40:  # alignment check against the stored colour features
        check.extend(embed([colour[y1:y2, x1:x2] for (x1, y1, x2, y2), _ in people]))
    if n % 300 == 0:
        print(f"daycare {n + 1} / {len(todo)}, {time.time() - start:.0f} s", flush=True)
stored = np.load(EV / "siglip2_features.npz")
assert list(stored["keys"]) == day_keys, "daycare picture order differs"
day_grey416 = np.concatenate(day_grey416)
assert len(day_grey416) == len(stored["crop_label"]), "daycare people count differs"
cos = (np.asarray(check[:40], np.float32) * stored["crop_emb"][:40].astype(np.float32)).sum(1)
print(f"alignment with stored colour features: lowest likeness {cos.min():.4f} (should be ~1)")
np.savez_compressed(OUT / "daycare_grey416.npz", crop_emb=day_grey416)
DG = torch.tensor(np.asarray(day_frames_grey, np.float32), device=eng.device)

# ---- Project3 train: sort its labels
train = []
seen = set()
for img in sorted((P3 / "train" / "images").glob("*.jpg")):
    base = img.name.split(".rf.")[0]
    if base in seen:
        continue
    seen.add(base)
    train.append((img, P3 / "train" / "labels" / (img.stem + ".txt")))


def kid_class(rows):
    a = {1: [], 2: []}
    for c, cx, cy, bw, bh in rows:
        if c in (1, 2):
            a[c].append(bw * bh)
    if not a[1] or not a[2]:
        return None
    by_count = 1 if len(a[1]) > len(a[2]) else 2 if len(a[2]) > len(a[1]) else None
    by_size = 2 if np.mean(a[1]) > np.mean(a[2]) else 1 if np.mean(a[2]) > np.mean(a[1]) else None
    return by_count if by_count is not None and by_count == by_size else None


votes = defaultdict(list)
train_rows = []
for img, lab in train:
    rows = read_rows(lab)
    k = kid_class(rows)
    train_rows.append((img, rows, k))
    if k is not None:
        votes[img.name.split("__")[1]].append(k)
clip_answer = {}
for clip, v in votes.items():
    top = max((1, 2), key=v.count)
    clip_answer[clip] = top if v.count(top) >= 0.9 * len(v) else None

items = []  # (path, split, [(box_rows mapped to 0 adult / 1 child)])
left = 0
for img, rows, k in train_rows:
    k = k if k is not None else clip_answer.get(img.name.split("__")[1])
    out = []
    for c, *rest in rows:
        if c == 3:
            out.append((0, *rest))
        elif c == 4:
            out.append((1, *rest))
        elif c in (1, 2) and k is not None:
            out.append((1 if c == k else 0, *rest))
    if out:
        items.append((img, "train", out))
    else:
        left += 1
print(f"Project3 train: {len(train)} source pictures, {left} left out (no sure labels)")
for split in ("valid", "test"):
    for img in sorted((EVAL_SET / split / "images").glob("*.jpg")):
        items.append((img, split, read_rows(EVAL_SET / split / "labels" / (img.stem + ".txt"))))

# ---- Project3 features
crop_emb, crop_label, crop_h, crop_frame = [], [], [], []
fkey, fsplit, fclip, fnear = [], [], [], []
for n, (img, split, rows) in enumerate(items):
    src = cv2.imread(str(img))
    if src is None:
        continue
    frame = cv2.resize(src, SIZE, interpolation=cv2.INTER_LINEAR)
    people = boxes(rows, *SIZE)
    if not people:
        continue
    fi = len(fkey)
    fkey.append(img.name.split(".rf.")[0])
    fsplit.append(split)
    fclip.append(img.name.split("__")[1])
    if split == "train":
        fnear.append("")
    else:
        f = torch.tensor(embed([grey(frame)]).astype(np.float32), device=eng.device)
        fnear.append(day_keys[int((f @ DG.T).argmax())])
    crop_emb.append(embed([frame[y1:y2, x1:x2] for (x1, y1, x2, y2), _ in people]))
    for (x1, y1, x2, y2), c in people:
        crop_label.append(c)
        crop_h.append(y2 - y1)
        crop_frame.append(fi)
    if n % 300 == 0:
        print(f"Project3 {n + 1} / {len(items)}, {time.time() - start:.0f} s", flush=True)
np.savez_compressed(OUT / "project3_features.npz", crop_emb=np.concatenate(crop_emb),
                    crop_label=np.array(crop_label), crop_h=np.array(crop_h), crop_frame=np.array(crop_frame),
                    frame_key=np.array(fkey), frame_split=np.array(fsplit), frame_clip=np.array(fclip),
                    frame_near=np.array(fnear))
lab = np.array(crop_label)
spl = np.array(fsplit)[np.array(crop_frame)]
for s in ("train", "valid", "test"):
    print(f"Project3 {s}: {int(lab[spl == s].sum())} kids, {int((1 - lab[spl == s]).sum())} adults")
print(f"done in {time.time() - start:.0f} s")
