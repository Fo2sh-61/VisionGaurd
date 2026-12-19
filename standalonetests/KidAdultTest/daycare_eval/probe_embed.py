"""Step 1 of the quick teach: SigLIP2 picture features for every daycare picture
(whole frame, to group pictures by camera) and every labelled person (to teach on).
Nothing is taught here. Writes <out>/siglip2_features.npz.
Usage: python -P probe_embed.py <dataset folder> <models folder> <out folder>
"""
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from safetensors.torch import load_file
from transformers import AutoConfig, AutoModel, AutoProcessor

DATA, MODELS, OUT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
SIZE = (1138, 640)
CLASSES = {0: "adult", 1: "child"}


def frames():
    seen, out = set(), []
    for split in ("train", "valid", "test"):
        for img in sorted((DATA / split / "images").glob("*.jpg")):
            key = img.name.split(".rf.")[0]
            if key not in seen:
                seen.add(key)
                out.append((key, img, DATA / split / "labels" / (img.stem + ".txt")))
    return out


def labels(path, w, h):
    out = []
    for line in path.read_text().split("\n"):
        p = line.split()
        if len(p) != 5:
            continue
        c, cx, cy, bw, bh = int(p[0]), *map(float, p[1:])
        x1, y1 = max(0, round((cx - bw / 2) * w)), max(0, round((cy - bh / 2) * h))
        x2, y2 = min(w, round((cx + bw / 2) * w)), min(h, round((cy + bh / 2) * h))
        if x2 - x1 >= 4 and y2 - y1 >= 4:
            out.append(((x1, y1, x2, y2), CLASSES[c]))
    return out


path = MODELS / "siglip2_base"
dev = "cuda"
model = AutoModel.from_config(AutoConfig.from_pretrained(path, local_files_only=True))
model.load_state_dict(load_file(str(path / "model.safetensors")), strict=False)
model = model.to(dev, torch.float16).eval()
proc = AutoProcessor.from_pretrained(path, local_files_only=True)


def embed(images_bgr):
    rgb = [cv2.cvtColor(c, cv2.COLOR_BGR2RGB) for c in images_bgr]
    with torch.inference_mode():
        px = proc(images=rgb, return_tensors="pt")["pixel_values"].to(dev, torch.float16)
        v = model.get_image_features(pixel_values=px).float()
        return (v / v.norm(dim=-1, keepdim=True)).cpu().numpy().astype(np.float16)


keys, frame_emb, crop_emb, crop_frame, crop_label, crop_h = [], [], [], [], [], []
start = time.time()
todo = frames()
for n, (key, img, lab) in enumerate(todo):
    src = cv2.imread(str(img))
    if src is None:
        continue
    frame = cv2.resize(src, SIZE, interpolation=cv2.INTER_LINEAR)
    people = labels(lab, *SIZE)
    if not people:
        continue
    fi = len(keys)
    keys.append(key)
    frame_emb.append(embed([frame])[0])
    crops = [frame[y1:y2, x1:x2] for (x1, y1, x2, y2), _ in people]
    for s in range(0, len(crops), 32):
        crop_emb.extend(embed(crops[s:s + 32]))
    for (x1, y1, x2, y2), c in people:
        crop_frame.append(fi)
        crop_label.append(1 if c == "child" else 0)
        crop_h.append(y2 - y1)
    if n % 200 == 0:
        print(f"{n + 1} / {len(todo)} pictures, {time.time() - start:.0f} s", flush=True)

np.savez_compressed(OUT / "siglip2_features.npz", keys=np.array(keys), frame_emb=np.array(frame_emb),
                    crop_emb=np.array(crop_emb), crop_frame=np.array(crop_frame),
                    crop_label=np.array(crop_label), crop_h=np.array(crop_h))
print(f"done: {len(keys)} pictures, {len(crop_label)} people, {time.time() - start:.0f} s")
