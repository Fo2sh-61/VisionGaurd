"""Fill ready_for_vg/: SigLIP2 picture half only, the chosen step, and check crops with the
answers the test app gives (taught.TaughtEngine with the chosen step).
Usage: python -P make_ready.py <KidAdultTest folder>
"""
import json
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(sys.argv[1])
OUT = ROOT / "ready_for_vg"
(OUT / "model").mkdir(parents=True, exist_ok=True)
(OUT / "step").mkdir(exist_ok=True)
(OUT / "check").mkdir(exist_ok=True)

from safetensors import safe_open  # noqa: E402
from safetensors.torch import save_file  # noqa: E402

src = ROOT / "models" / "siglip2_base"
with safe_open(str(src / "model.safetensors"), framework="pt") as f:
    vision = {k: f.get_tensor(k).contiguous() for k in f.keys() if k.startswith("vision_model.")}
save_file(vision, str(OUT / "model" / "vision_model.safetensors"))
cfg = json.loads((src / "config.json").read_text())
(OUT / "model" / "config.json").write_text(json.dumps(cfg, indent=2))
shutil.copy2(src / "preprocessor_config.json", OUT / "model" / "preprocessor_config.json")
shutil.copy2(ROOT / "models" / "kid_adult_teach" / "siglip2_child_adult_p3.npz", OUT / "step" / "child_adult_step.npz")
shutil.copy2(ROOT / "models" / "kid_adult_teach" / "about_p3.json", OUT / "step" / "about.json")
print(f"picture half: {len(vision)} tensors, {sum(t.numel() for t in vision.values()) / 1e6:.0f} M numbers, "
      f"{(OUT / 'model' / 'vision_model.safetensors').stat().st_size / 1e6:.0f} MB")

# Check crops: 12 people (6 kids, 6 adults) from 4 daycare test pictures, read by the TEST APP's code.
sys.path.insert(0, str(ROOT))
import taught  # noqa: E402
from ages import AgeEngine  # noqa: E402

eng = taught.TaughtEngine(AgeEngine())
step = np.load(OUT / "step" / "child_adult_step.npz")
import torch  # noqa: E402
eng.weight = torch.tensor(step["weight"], device=eng.device)
eng.bias, eng.scale = float(step["bias"][0]), float(step["scale"])
DAY = Path(r"E:\VG-testdata\daycare\data\test")
crops, names, want = [], [], {"0": 6, "1": 6}
for lab in sorted((DAY / "labels").glob("*.txt")):
    img = cv2.resize(cv2.imread(str(DAY / "images" / (lab.stem + ".jpg"))), (1138, 640))
    for line in lab.read_text().split("\n"):
        p = line.split()
        if len(p) != 5 or want.get(p[0], 0) == 0:
            continue
        cx, cy, bw, bh = map(float, p[1:])
        x1, y1, x2, y2 = (round((cx - bw / 2) * 1138), round((cy - bh / 2) * 640),
                          round((cx + bw / 2) * 1138), round((cy + bh / 2) * 640))
        x1, y1, x2, y2 = max(0, x1), max(0, y1), min(1138, x2), min(640, y2)
        if min(x2 - x1, y2 - y1) < 40:
            continue
        want[p[0]] -= 1
        n = f"{'kid' if p[0] == '1' else 'adult'}_{len(names):02d}.png"
        cv2.imwrite(str(OUT / "check" / n), img[y1:y2, x1:x2])  # png: no new compression
        crops.append(cv2.imread(str(OUT / "check" / n)))
        names.append(n)
    if not any(want.values()):
        break
got = eng.chances(crops)
(OUT / "check" / "expected.json").write_text(json.dumps({n: round(g, 5) for n, g in zip(names, got)}, indent=1))
for n, g in zip(names, got):
    print(f"  {n}: chance of a child {g:.3f}")
