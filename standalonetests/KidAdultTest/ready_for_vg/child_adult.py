"""Child or adult, from one person's box: the reference reader for VisionGuard.

Self-contained: needs only torch, transformers (tested 4.51.0), safetensors, numpy and
opencv, plus the two folders next to this file:
  model/  SigLIP2 base, picture half only (Google, Apache-2.0)
  step/   the taught child/adult step (3.8 KB)

    reader = ChildAdult()                       # loads from this folder
    chances = reader.chances([crop1, crop2])    # BGR person crops -> chance of a child, 0..1

A crop is the person's box cut from the camera picture as it is (no padding, no
squaring); the SigLIP processor squeezes it to 224 x 224 itself. Boxes under 24 px on
a side were never read in the tests.

Run this file to check a copy reads exactly as the original:
    python child_adult.py        -> compares against check/expected.json
    python child_adult.py cpu    -> the same, on the processor
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np
import torch

HERE = Path(__file__).resolve().parent


class ChildAdult:
    def __init__(self, folder: Path = HERE, device: str | None = None, half: bool | None = None):
        from safetensors.torch import load_file
        from transformers import SiglipImageProcessor, SiglipVisionConfig, SiglipVisionModel

        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        half = (self.device != "cpu") if half is None else half
        self.dtype = torch.float16 if half else torch.float32
        cfg = SiglipVisionConfig.from_pretrained(folder / "model", local_files_only=True)
        net = SiglipVisionModel(cfg)  # built empty, then filled: avoids transformers' accelerate path
        net.load_state_dict(load_file(str(folder / "model" / "vision_model.safetensors")), strict=True)
        self.net = net.to(self.device, self.dtype).eval()
        self.proc = SiglipImageProcessor.from_pretrained(folder / "model", local_files_only=True)
        step = np.load(folder / "step" / "child_adult_step.npz")
        self.weight = torch.tensor(step["weight"], device=self.device)
        self.bias = float(step["bias"][0])
        self.scale = float(step["scale"])

    def chances(self, crops_bgr: list[np.ndarray], batch: int = 16) -> list[float]:
        out: list[float] = []
        with torch.inference_mode():
            for s in range(0, len(crops_bgr), batch):
                rgb = [cv2.cvtColor(c, cv2.COLOR_BGR2RGB) for c in crops_bgr[s:s + batch]]
                px = self.proc(images=rgb, return_tensors="pt")["pixel_values"].to(self.device, self.dtype)
                v = self.net(pixel_values=px).pooler_output.float()
                v = v / v.norm(dim=-1, keepdim=True)
                out.extend(torch.sigmoid(v @ self.weight * self.scale + self.bias).tolist())
        return out


if __name__ == "__main__":
    expected = json.loads((HERE / "check" / "expected.json").read_text())
    reader = ChildAdult(device=sys.argv[1] if len(sys.argv) > 1 else None)  # e.g. "cpu"
    names = sorted(expected)
    got = reader.chances([cv2.imread(str(HERE / "check" / n)) for n in names])
    worst = max(abs(g - expected[n]) for n, g in zip(names, got))
    same = sum((g >= 0.5) == (expected[n] >= 0.5) for n, g in zip(names, got))
    print(f"{len(names)} check crops on {reader.device}: largest difference {worst:.4f}, same call {same}/{len(names)}")
    sys.exit(0 if worst < 0.02 and same == len(names) else 1)
