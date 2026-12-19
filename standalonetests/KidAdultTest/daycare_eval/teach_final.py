"""Teach the final "child or adult" step on ALL daycare people and save it for the
test app. Same recipe as the scored tests (probe_train.py / fairness_sites.py):
logistic step on SigLIP2 picture features, kids and adults weighted equally.
Usage: python -P teach_final.py <out folder> <models folder>
"""
import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np
import torch

D, MODELS = Path(sys.argv[1]), Path(sys.argv[2])
z = np.load(D / "siglip2_features.npz")
X = torch.tensor(z["crop_emb"].astype(np.float32))
y = torch.tensor(z["crop_label"].astype(np.float32))

w = torch.zeros(X.shape[1], requires_grad=True)
b = torch.zeros(1, requires_grad=True)
pos = y.mean()
weight = torch.where(y > 0.5, 0.5 / pos, 0.5 / (1 - pos))
opt = torch.optim.LBFGS([w, b], max_iter=200, line_search_fn="strong_wolfe")


def closure():
    opt.zero_grad()
    loss = (torch.nn.functional.binary_cross_entropy_with_logits(X @ w * 10 + b, y, weight=weight)
            + 1e-3 * (w ** 2).sum())
    loss.backward()
    return loss


opt.step(closure)
p = torch.sigmoid(X @ w.detach() * 10 + b.detach()).numpy()
lab = y.numpy()
out = MODELS / "kid_adult_teach"
out.mkdir(exist_ok=True)
np.savez(out / "siglip2_child_adult.npz", weight=w.detach().numpy().astype(np.float32),
         bias=b.detach().numpy().astype(np.float32), scale=np.float32(10.0))
(out / "about.json").write_text(json.dumps({
    "what": "Child-or-adult step on top of SigLIP2 base (models/siglip2_base) picture features of one person crop. "
            "p_child = sigmoid(scale * (features . weight) + bias), features L2-normalised.",
    "taught_on": f"{len(lab)} labelled people ({int(lab.sum())} kids, {int((1 - lab).sum())} adults) from "
                 "E:/VG-testdata/daycare (Roboflow 'daycare' v2, CC BY 4.0), pictures stretched to 1138x640",
    "taught": dt.datetime.now().isoformat(timespec="minutes"),
    "scores": "new nursery 92 % separation (kids right 94 %, adults right 73 %); see daycare_eval/fairness_sites.py",
    "licence": "SigLIP2: Apache-2.0. Dataset: CC BY 4.0 (credit Roboflow user 'daycare').",
}, indent=2), encoding="utf-8")
print(f"saved {out / 'siglip2_child_adult.npz'} ({(out / 'siglip2_child_adult.npz').stat().st_size} bytes); "
      f"on its own teaching pictures: kids right {(p[lab == 1] >= 0.5).mean():.1%}, adults right {(p[lab == 0] < 0.5).mean():.1%}")
