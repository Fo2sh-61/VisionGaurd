"""Step 2 of the quick teach: a tiny "child or adult" step on top of SigLIP2's
picture features, taught on some cameras and scored on cameras it never saw.

Cameras are not named in the dataset, so pictures are grouped by how alike the
whole frames look (same room = same group). Groups are split into 5 parts;
each part is scored by a teach taught on the other 4 ("new nursery" test).
A second run splits pictures at random instead ("taught on the nursery's own
cameras" test). Writes probe_newcam.csv and probe_samecam.csv for score.py.
Usage: python -P probe_train.py <out folder>
"""
import csv
import sys
from pathlib import Path

import numpy as np
import torch
from scipy.cluster.hierarchy import fcluster, linkage

D = Path(sys.argv[1])
z = np.load(D / "siglip2_features.npz")
F = z["frame_emb"].astype(np.float32)
X = torch.tensor(z["crop_emb"].astype(np.float32))
y = torch.tensor(z["crop_label"].astype(np.float32))
cf, ch, keys = z["crop_frame"], z["crop_h"], z["keys"]

# Group pictures by camera view.
L = linkage(F, method="average", metric="cosine")
for t in (0.10, 0.15, 0.20, 0.25, 0.30):
    g = fcluster(L, t=t, criterion="distance")
    sizes = np.bincount(g)[1:]
    if sizes.max() <= 0.3 * len(F):
        break
print(f"camera groups: {len(sizes)} (threshold {t}), biggest {sizes.max()} pictures, "
      f"groups with 10+ pictures: {(sizes >= 10).sum()}")


def folds_by_group(groups, k=5):
    order = sorted(set(groups), key=lambda q: -np.sum(groups == q))
    load, fold_of = np.zeros(k), {}
    for q in order:
        f = int(load.argmin())
        fold_of[q] = f
        load[f] += np.sum(groups == q)
    return np.array([fold_of[q] for q in groups])


def teach(Xtr, ytr):
    w = torch.zeros(X.shape[1], requires_grad=True)
    b = torch.zeros(1, requires_grad=True)
    pos = ytr.mean()
    weight = torch.where(ytr > 0.5, 0.5 / pos, 0.5 / (1 - pos))
    opt = torch.optim.LBFGS([w, b], max_iter=200, line_search_fn="strong_wolfe")

    def closure():
        opt.zero_grad()
        loss = (torch.nn.functional.binary_cross_entropy_with_logits(Xtr @ w * 10 + b, ytr, weight=weight)
                + 1e-3 * (w ** 2).sum())
        loss.backward()
        return loss
    opt.step(closure)
    return w.detach(), b.detach()


def run(frame_fold, name):
    p = np.zeros(len(y))
    for f in range(5):
        test = torch.tensor(frame_fold[cf] == f)
        w, b = teach(X[~test], y[~test])
        p[test.numpy()] = torch.sigmoid(X[test] @ w * 10 + b).numpy()
    with open(D / f"{name}.csv", "w", newline="", encoding="utf-8") as fh:
        wr = csv.writer(fh)
        wr.writerow(["picture", "labelled_as", "box_w", "box_h", "p_child", "all_groups"])
        for i in range(len(y)):
            wr.writerow([keys[cf[i]], "child" if y[i] > 0.5 else "adult", "", int(ch[i]), f"{p[i]:.4f}", ""])
    print(f"wrote {name}.csv")


run(folds_by_group(g), "probe_newcam")
rng = np.random.default_rng(7)
run(rng.integers(0, 5, len(F)), "probe_samecam")
