"""Score person-crop classifiers on the labelled daycare dataset.

Each labelled person box is cut out of the picture (stretched back to 16:9,
1138 x 640, like the MiVOLO test) and given to the model, which answers
"how likely is this a child" (0..1). No person finder is involved: this
measures the kid/adult call alone, on every labelled person.

Models:
  siglip2  google/siglip2-base-patch16-224, zero-shot: the crop is compared with
           written descriptions of a child and of an adult (fixed below, chosen
           before seeing any result, never tuned on this data)
  awiros   Awiros person-attribute ONNX, its age head (see AWIROS_* below)

Reads E:\\VG-testdata\\daycare (never writes there). Writes <out>/<model>.csv.
Usage: python -P crops_eval.py <model> <dataset folder> <models folder> <out folder>
"""
import csv
import sys
import time
from pathlib import Path

import cv2
import numpy as np

MODEL, DATA, MODELS, OUT = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
SIZE = (1138, 640)
CLASSES = {0: "adult", 1: "child"}

# Written descriptions for SigLIP2: three phrasings x three words per side, averaged.
TEMPLATES = ["a photo of a {}.", "a CCTV camera image of a {}.", "a low resolution photo of a {}."]
CHILD_WORDS = ["child", "toddler", "kid"]
ADULT_WORDS = ["adult", "woman", "man"]


def frames():
    seen, out = set(), []
    for split in ("train", "valid", "test"):
        for img in sorted((DATA / split / "images").glob("*.jpg")):
            key = img.name.split(".rf.")[0]
            if key not in seen:
                seen.add(key)
                out.append((img, DATA / split / "labels" / (img.stem + ".txt")))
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


class SigLIP2:
    def __init__(self):
        import torch
        from safetensors.torch import load_file
        from transformers import AutoConfig, AutoModel, AutoProcessor
        self.torch = torch
        path = MODELS / "siglip2_base"
        self.dev = "cuda" if torch.cuda.is_available() else "cpu"
        # Built from its settings file and loaded by hand: transformers 4.51.0's
        # from_pretrained needs the "accelerate" add-on, which this copy does not have.
        model = AutoModel.from_config(AutoConfig.from_pretrained(path, local_files_only=True))
        result = model.load_state_dict(load_file(str(path / "model.safetensors")), strict=False)
        if result.missing_keys or result.unexpected_keys:
            print("weights not matching:", result.missing_keys[:5], result.unexpected_keys[:5])
        self.model = model.to(self.dev, torch.float16 if self.dev == "cuda" else torch.float32).eval()
        self.proc = AutoProcessor.from_pretrained(path, local_files_only=True)
        with torch.inference_mode():
            embs = []
            for words in (CHILD_WORDS, ADULT_WORDS):
                texts = [t.format(w) for t in TEMPLATES for w in words]
                tok = self.proc(text=texts, padding="max_length", max_length=64, return_tensors="pt").to(self.dev)
                e = self.model.get_text_features(**tok).float()
                e = e / e.norm(dim=-1, keepdim=True)
                e = e.mean(0)
                embs.append(e / e.norm())
            self.text = torch.stack(embs)  # [child, adult]
            self.scale = self.model.logit_scale.exp().float()
            self.bias = self.model.logit_bias.float()

    def p_child(self, crops):
        torch = self.torch
        rgb = [cv2.cvtColor(c, cv2.COLOR_BGR2RGB) for c in crops]
        with torch.inference_mode():
            px = self.proc(images=rgb, return_tensors="pt")["pixel_values"].to(self.dev, self.model.dtype)
            v = self.model.get_image_features(pixel_values=px).float()
            v = v / v.norm(dim=-1, keepdim=True)
            logits = v @ self.text.T * self.scale + self.bias  # [n, 2]
            return torch.softmax(logits, dim=1)[:, 0].cpu().numpy()


class Awiros:
    def __init__(self):
        import onnxruntime as ort
        self.sess = ort.InferenceSession(str(MODELS / "awiros_par" / "person-attribute-recognition-model-17-attrs.onnx"),
                                         providers=["CPUExecutionProvider"])
        inp = self.sess.get_inputs()[0]
        self.input_name = inp.name
        self.h, self.w = AWIROS_SIZE
        self.out_index = [o.name for o in self.sess.get_outputs()].index(AWIROS_AGE_OUTPUT)

    def p_child(self, crops):
        # The file divides by 255 and normalises by itself, and its outputs are
        # already chances adding up to 1: raw RGB 0-255 in, used as is.
        batch = np.stack([cv2.resize(cv2.cvtColor(c, cv2.COLOR_BGR2RGB), (self.w, self.h),
                                     interpolation=cv2.INTER_LINEAR) for c in crops]).astype(np.float32)
        p = self.sess.run(None, {self.input_name: batch.transpose(0, 3, 1, 2)})[self.out_index]
        self.extra = [" ".join(f"{v:.3f}" for v in row) for row in p]
        return p[:, AWIROS_CHILD_CLASSES].sum(axis=1)


# From the ONNX file itself (input 224 x 224, normalisation inside) and from the
# two nursery-ad stills, NOT from the daycare test (awiros_inspect.py): the three
# adults landed in group 1; the kids in groups 0, 4 and once 3. Group 2 never
# came up. The groups' meanings are not documented by Awiros.
AWIROS_SIZE = (224, 224)
AWIROS_AGE_OUTPUT = "age"
AWIROS_CHILD_CLASSES = [0, 3, 4]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    model = SigLIP2() if MODEL == "siglip2" else Awiros()
    todo = frames()
    start = time.time()
    with open(OUT / f"{MODEL}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["picture", "labelled_as", "box_w", "box_h", "p_child", "all_groups"])
        for n, (img, lab) in enumerate(todo):
            src = cv2.imread(str(img))
            if src is None:
                continue
            frame = cv2.resize(src, SIZE, interpolation=cv2.INTER_LINEAR)
            people = labels(lab, *SIZE)
            if not people:
                continue
            crops = [frame[y1:y2, x1:x2] for (x1, y1, x2, y2), _ in people]
            ps, extra = [], []
            for s in range(0, len(crops), 32):
                ps.extend(model.p_child(crops[s:s + 32]).tolist())
                extra.extend(getattr(model, "extra", [""] * len(crops[s:s + 32])))
            for ((x1, y1, x2, y2), c), p, e in zip(people, ps, extra):
                w.writerow([img.name.split(".rf.")[0], c, x2 - x1, y2 - y1, f"{p:.4f}", e])
            if n % 50 == 0 or n == len(todo) - 1:
                (OUT / f"{MODEL}_progress.txt").write_text(f"{n + 1} / {len(todo)} pictures, {time.time() - start:.0f} s\n")
    (OUT / f"{MODEL}_progress.txt").write_text(f"done {len(todo)} pictures in {time.time() - start:.0f} s\n")


if __name__ == "__main__":
    main()
