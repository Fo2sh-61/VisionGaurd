"""Teach the child/adult step on ALL daycare people + ALL Project3 people (valid, test and
one version of each train picture) (recipe '+p3all' in retrain_compare.py; adding grey
daycare copies, '+p3all+g', gave no gain). Saved NEXT TO the app's model, not over it:
models/kid_adult_teach/siglip2_child_adult_p3.npz (+ about_p3.json).
Usage: python -P teach_final_p3.py <daycare_eval folder> <models folder>
"""
import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np
import torch

D, MODELS = Path(sys.argv[1]), Path(sys.argv[2])
z, p = np.load(D / "siglip2_features.npz"), np.load(D / "project3_features.npz")
X = torch.tensor(np.concatenate([z["crop_emb"], p["crop_emb"]]).astype(np.float32))
y = torch.tensor(np.concatenate([z["crop_label"], p["crop_label"]]).astype(np.float32))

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
pr = torch.sigmoid(X @ w.detach() * 10 + b.detach()).numpy()
lab = y.numpy()
out = MODELS / "kid_adult_teach"
np.savez(out / "siglip2_child_adult_p3.npz", weight=w.detach().numpy().astype(np.float32),
         bias=b.detach().numpy().astype(np.float32), scale=np.float32(10.0))
(out / "about_p3.json").write_text(json.dumps({
    "what": "Same child-or-adult step as siglip2_child_adult.npz, taught on more pictures.",
    "taught_on": f"{len(lab)} people rows ({int(lab.sum())} kid, {int((1 - lab).sum())} adult): daycare in colour "
                 "and Roboflow 'Project3' v1 (workspace2-ys4oh, CC BY 4.0; grey)",
    "taught": dt.datetime.now().isoformat(timespec="minutes"),
    "scores": "see daycare_eval/retrain_compare.py, recipe '+p3all'",
    "licence": "SigLIP2: Apache-2.0. Datasets: CC BY 4.0 (credit Roboflow users 'daycare' and 'Workspace2').",
}, indent=2), encoding="utf-8")
print(f"saved {out / 'siglip2_child_adult_p3.npz'}; on its own teaching rows: kids right "
      f"{(pr[lab == 1] >= 0.5).mean():.1%}, adults right {(pr[lab == 0] < 0.5).mean():.1%}")
