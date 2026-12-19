"""The taught child/adult model: child or adult from a person's whole box.

Two parts, both in models/:
  siglip2_base/                          Google's SigLIP2 picture model (Apache-2.0); only its
                                         picture half is loaded
  kid_adult_teach/siglip2_child_adult_p3.npz  a small step taught on 44,709 labelled people from
                                         ceiling cameras in daycares (Roboflow 'daycare' and
                                         'Project3', CC BY 4.0) by daycare_eval/teach_final_p3.py
                                         (the older siglip2_child_adult.npz is kept as a backup)

It gives a chance that the person is a child (0 to 1), not an age. Scored on a
nursery it was not taught on: colour kids right 89 %, adults right 76 %; black-and-
white kids 87 %, adults 74 % (daycare_eval/retrain_compare.py). Also handed to
VisionGuard as ready_for_vg/. People are found by the same person
finder as the MiVOLO path (ages.AgeEngine).

Each person is read exactly as in the tests (daycare_eval/probe_embed.py): the
person box cut from the picture, prepared by SigLIP's own image processor
(squeezed to 224 x 224), its picture features made length 1.

Nothing here imports from or writes to E:\\VisionGuard.
"""
from __future__ import annotations

import time

import cv2
import numpy as np
import torch

from ages import MODELS, Person, Reading

MIN_SIDE = 24   # a person box smaller than this on either side is not read
BATCH = 16


class TaughtEngine:
    def __init__(self, finder):
        """finder: the AgeEngine, for its person finder and its device."""
        from safetensors import safe_open
        from transformers import AutoConfig, SiglipImageProcessor, SiglipVisionModel

        self.finder = finder
        self.device, self.dtype, self.cuda = finder.device, finder.dtype, finder.cuda
        path = MODELS / "siglip2_base"
        cfg = AutoConfig.from_pretrained(path, local_files_only=True)
        net = SiglipVisionModel(cfg.vision_config)
        with safe_open(str(path / "model.safetensors"), framework="pt") as f:
            weights = {k: f.get_tensor(k) for k in f.keys() if k.startswith("vision_model.")}
        net.load_state_dict(weights, strict=True)
        self.net = net.to(self.device, self.dtype).eval()
        self.proc = SiglipImageProcessor.from_pretrained(path, local_files_only=True)
        step = np.load(MODELS / "kid_adult_teach" / "siglip2_child_adult_p3.npz")
        self.weight = torch.tensor(step["weight"], device=self.device)
        self.bias = float(step["bias"][0])
        self.scale = float(step["scale"])
        self.analyse(np.zeros((480, 640, 3), np.uint8))  # warm-up

    def chances(self, crops_bgr: list) -> list[float]:
        out = []
        with torch.inference_mode():
            for s in range(0, len(crops_bgr), BATCH):
                rgb = [cv2.cvtColor(c, cv2.COLOR_BGR2RGB) for c in crops_bgr[s:s + BATCH]]
                px = self.proc(images=rgb, return_tensors="pt")["pixel_values"].to(self.device, self.dtype)
                v = self.net(pixel_values=px).pooler_output.float()
                v = v / v.norm(dim=-1, keepdim=True)
                out.extend(torch.sigmoid(v @ self.weight * self.scale + self.bias).tolist())
        return out

    def analyse(self, frame: np.ndarray) -> Reading:
        reading = Reading()
        t0 = time.perf_counter()
        people = self.finder._drop_double_boxes(self.finder._find_people(frame))
        t1 = time.perf_counter()
        fh, fw = frame.shape[:2]
        crops, who = [], []
        for box in people:
            x1, y1, x2, y2 = (int(v) for v in box)
            p = Person(box=(x1, y1, x2, y2))
            x1, y1, x2, y2 = max(0, x1), max(0, y1), min(fw, x2), min(fh, y2)
            if x2 - x1 < MIN_SIDE or y2 - y1 < MIN_SIDE:
                p.why_none = "too small to read"
            else:
                p.used = "whole body"
                crops.append(frame[y1:y2, x1:x2])
                who.append(p)
            reading.people.append(p)
        if who:
            for p, chance in zip(who, self.chances(crops)):
                p.p_child = chance
        if self.cuda:
            torch.cuda.synchronize()
        t2 = time.perf_counter()
        reading.ms_people, reading.ms_faces, reading.ms_ages = 1000 * (t1 - t0), 0.0, 1000 * (t2 - t1)
        return reading
